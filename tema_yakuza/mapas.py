"""Marcações e ajustes nos mapas do tema Yakuza (ver DOCUMENTACAO.md, seção 9).

- Mapa detalhado (surfaces\\maps\\NNN.dds): tiles da interface de referência (interface de referência, com os materiais e a
  arte da região estendida) regravados em DXT1 e aplicados inteiros.
- World bosses no mapa M (surfaces\\ingame\\world.dds): marcador + nome nas posições de bosses.json.
- Edição de DDS mexendo só nos blocos 4x4 tocados (o resto do arquivo fica byte a byte igual).
"""
import hashlib
import io
import json
import os
import re
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
RE_TILE = re.compile(r"surfaces\\maps\\\d{3}\.dds")


class MapasErro(Exception):
    pass


def sha(b):
    return hashlib.sha256(b).hexdigest()


def abrir(dados):
    im = Image.open(io.BytesIO(dados))
    im.load()
    return im.convert("RGBA")


# ================================================================ DDS: edição por regiões

def info_dds(d):
    if d[:4] != b"DDS ":
        raise MapasErro("não é DDS")
    H, W, _pitch, _depth, mips = struct.unpack_from("<5I", d, 12)
    fl, four, bits = struct.unpack_from("<I4sI", d, 80)
    masks = struct.unpack_from("<4I", d, 92)
    if fl & 0x4:
        if four not in (b"DXT1", b"DXT3", b"DXT5"):
            raise MapasErro(f"formato {four!r} não suportado")
        return {"W": W, "H": H, "mips": max(1, mips), "formato": four.decode(),
                "bloco": 8 if four == b"DXT1" else 16, "masks": None}
    if fl & 0x40 and bits == 32:
        return {"W": W, "H": H, "mips": max(1, mips), "formato": "ARGB32", "bloco": None, "masks": masks}
    raise MapasErro(f"pixel format {fl:#x}/{bits} bits não suportado")


def _tam_nivel(inf, k):
    w, h = max(1, inf["W"] >> k), max(1, inf["H"] >> k)
    if inf["bloco"]:
        return w, h, max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * inf["bloco"]
    return w, h, w * h * 4


def _alinhar(r, w, h):
    x0, y0, x1, y1 = r
    return (max(0, x0 // 4 * 4), max(0, y0 // 4 * 4), min(w, -(-x1 // 4) * 4), min(h, -(-y1 // 4) * 4))


def _escrever_blocos(buf, off, inf, wl, im, reg):
    x0, y0, x1, y1 = reg
    if x1 <= x0 or y1 <= y0:
        return
    tmp = io.BytesIO()
    im.crop(reg).save(tmp, "DDS", pixel_format=inf["formato"])
    blocos = tmp.getvalue()[128:]
    bw, bh = (x1 - x0) // 4, (y1 - y0) // 4
    linha = max(1, (wl + 3) // 4)
    for by in range(bh):
        o = by * bw * inf["bloco"]
        dst = off + ((y0 // 4 + by) * linha + x0 // 4) * inf["bloco"]
        buf[dst:dst + bw * inf["bloco"]] = blocos[o:o + bw * inf["bloco"]]


def _escrever_argb(buf, off, inf, wl, im, reg):
    x0, y0, x1, y1 = reg
    px = np.asarray(im.crop(reg).convert("RGBA"), dtype=np.uint32)
    val = np.zeros(px.shape[:2], dtype=np.uint32)
    for c, mask in enumerate(inf["masks"]):
        if mask:
            shift = (mask & -mask).bit_length() - 1
            val |= (px[..., c] << shift) & mask
    linhas = val.astype("<u4").tobytes()
    passo = (x1 - x0) * 4
    for yy in range(y1 - y0):
        dst = off + ((y0 + yy) * wl + x0) * 4
        buf[dst:dst + passo] = linhas[yy * passo:(yy + 1) * passo]


def editar_dds(dados, im_nova, regioes):
    """Grava im_nova (RGBA, mesmo tamanho) só nas regiões dadas, no formato original.
    Nível 0: só os blocos 4x4 tocados mudam. Mipmaps: as mesmas regiões são refeitas a partir do nível 0
    novo (níveis menores que 4x4 ficam como estão)."""
    inf = info_dds(dados)
    if im_nova.size != (inf["W"], inf["H"]):
        raise MapasErro(f"tamanho {im_nova.size} diferente do DDS {inf['W']}x{inf['H']}")
    buf = bytearray(dados)
    escrever = _escrever_blocos if inf["bloco"] else _escrever_argb
    alinhadas = [_alinhar(r, inf["W"], inf["H"]) if inf["bloco"] else r for r in regioes]
    off = 128
    w0, h0, t0 = _tam_nivel(inf, 0)
    for reg in alinhadas:
        escrever(buf, off, inf, w0, im_nova.convert("RGBA"), reg)
    if inf["mips"] > 1:
        nivel0 = abrir(bytes(buf))
        off += t0
        for k in range(1, inf["mips"]):
            wl, hl, tl = _tam_nivel(inf, k)
            if off + tl > len(buf):
                break
            if (inf["bloco"] and (wl < 4 or hl < 4)) or wl < 1 or hl < 1:
                off += tl
                continue
            reduzida = nivel0.resize((wl, hl), Image.BOX)
            for (x0, y0, x1, y1) in regioes:
                r = (x0 >> k, y0 >> k, max((x1 >> k), (x0 >> k) + 1), max((y1 >> k), (y0 >> k) + 1))
                r = _alinhar(r, wl, hl) if inf["bloco"] else r
                escrever(buf, off, inf, wl, reduzida, r)
            off += tl
    return bytes(buf), alinhadas


def conferir_fora(original, novo, regioes_alinhadas):
    """Nível 0: fora das regiões (alinhadas aos blocos) a imagem decodificada é idêntica."""
    a, b = np.asarray(abrir(original)), np.asarray(abrir(novo))
    fora = np.ones(a.shape[:2], bool)
    for (x0, y0, x1, y1) in regioes_alinhadas:
        fora[y0:y1, x0:x1] = False
    if not np.array_equal(a[fora], b[fora]):
        raise MapasErro("pixels fora das áreas editadas mudaram")


# ================================================================ mapa detalhado (tiles da referência)

def codificar_como(original, im, formato="DXT1"):
    """Grava im no formato pedido mantendo o cabeçalho DDS do original quando ele já é desse formato
    sem mipmaps (mesmo tamanho de arquivo). Senão, devolve o DDS gerado pelo Pillow."""
    buf = io.BytesIO()
    im.convert("RGBA").save(buf, "DDS", pixel_format=formato)
    novo = buf.getvalue()
    try:
        inf = info_dds(original)
    except MapasErro:
        return novo
    if inf["formato"] == formato and inf["mips"] <= 1 and (inf["W"], inf["H"]) == im.size \
            and len(original) == len(novo):
        return original[:128] + novo[128:]
    return novo


def importar_tiles(ref, srv, pasta, cfg, log=print):
    """Copia da referência (só leitura) os tiles surfaces\\maps\\NNN.dds diferentes do servidor,
    regravados no formato de cfg["formato"] (DXT1), para pasta + tiles.json. Devolve o índice."""
    os.makedirs(pasta, exist_ok=True)
    formato = cfg.get("formato", "DXT1")
    # origem neutra: o índice vai para o repositório público e não pode citar a interface de onde os tiles vieram
    indice = {"origem": "interface de referência (surfaces.pck)", "formato": formato, "tiles": []}
    for k in sorted(n for n in srv.names() if RE_TILE.fullmatch(n)):
        if ref.find(k) is None:
            continue
        dr, ds = ref.read_name(k), srv.read_name(k)
        if dr == ds:
            continue
        dados = codificar_como(ds, abrir(dr), formato)
        nome = k.split("\\")[-1]
        with open(os.path.join(pasta, nome), "wb") as f:
            f.write(dados)
        indice["tiles"].append({"tile": k, "arquivo": nome, "sha256": sha(dados), "tamanho": len(dados),
                                "sha256_referencia": sha(dr), "mesmo_tamanho_do_servidor": len(dados) == len(ds)})
    with open(os.path.join(pasta, "tiles.json"), "w", encoding="utf-8") as f:
        json.dump(indice, f, ensure_ascii=False, indent=1)
    iguais = sum(1 for x in indice["tiles"] if x["mesmo_tamanho_do_servidor"])
    log(f"  mapa detalhado: {len(indice['tiles'])} tiles importados em {formato} "
        f"({iguais} com o mesmo tamanho do tile do servidor)")
    return indice


def aplicar_tiles(mescla, pasta, log=print):
    """{tile: bytes} dos tiles guardados (conferidos pelo sha256) e imagens para a prévia."""
    p = os.path.join(pasta, "tiles.json")
    if not os.path.isfile(p):
        log("  mapa detalhado: nenhum tile importado (rode 'mapas importar-tiles')")
        return {}, {}
    with open(p, encoding="utf-8") as f:
        indice = json.load(f)
    novos, imagens = {}, {}
    for x in indice["tiles"]:
        arq = os.path.join(pasta, x["arquivo"])
        with open(arq, "rb") as f:
            dados = f.read()
        if sha(dados) != x["sha256"]:
            raise MapasErro(f"tile alterado (hash não confere): {arq}")
        if mescla.find(x["tile"]) is None:
            raise MapasErro(f"{x['tile']} não existe no pacote")
        novos[x["tile"].lower()] = dados
        imagens[x["tile"]] = abrir(dados)
    log(f"  mapa detalhado: {len(novos)} tiles da referência ({indice['formato']})")
    return novos, imagens


# ================================================================ world bosses (mapa M)

def ajuste_afim(pts_de, pts_para):
    """Matriz 2x3 por mínimos quadrados e erro residual máximo (px)."""
    A = np.array([[x, y, 1] for x, y in pts_de], float)
    B = np.array(pts_para, float)
    M, *_ = np.linalg.lstsq(A, B, rcond=None)
    erro = float(np.abs(A @ M - B).max()) if len(A) else 0.0
    return M.T, erro


def _fonte(cam, tam):
    try:
        return ImageFont.truetype(cam, tam)
    except OSError:
        return ImageFont.truetype("arialbd.ttf", tam)


def marcador_padrao(px):
    """Marcador provisório (antes de aprovar o marcador_boss): losango vermelho com borda preta."""
    s = px * 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = s // 2
    d.polygon([(c, 4), (s - 4, c), (c, s - 4), (4, c)], fill=(200, 16, 24, 255), outline=(0, 0, 0, 255), width=s // 10)
    return im.resize((px, px), Image.LANCZOS)


TIERS = (1, 2, 3, "rainha")


def mascara_bandana(im, sat_min=0.45, dif_min=60):
    """Pixels vermelhos saturados (a bandana) de um marcador RGBA: bool HxW."""
    a = np.asarray(im.convert("RGBA")).astype(float)
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    mx, mn = a[..., :3].max(2), a[..., :3].min(2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0)
    return (al > 0) & (r >= mx) & (r - g > dif_min) & (r - b > dif_min) & (sat > sat_min)


def recolorir_bandana(im, matiz_graus, fator_v=1.0, fator_s=1.0):
    """Troca a matiz só da bandana vermelha (mantém crânio, contorno e transparência)."""
    rgba = im.convert("RGBA")
    m = mascara_bandana(rgba)
    hsv = np.asarray(rgba.convert("RGB").convert("HSV")).astype(float)
    hsv[..., 0] = np.where(m, matiz_graus / 360 * 255, hsv[..., 0])
    hsv[..., 1] = np.where(m, np.clip(hsv[..., 1] * fator_s, 0, 255), hsv[..., 1])
    hsv[..., 2] = np.where(m, np.clip(hsv[..., 2] * fator_v, 0, 255), hsv[..., 2])
    rgb = Image.fromarray(hsv.astype(np.uint8), "HSV").convert("RGB")
    out = rgb.convert("RGBA")
    out.putalpha(rgba.getchannel("A"))
    return out


def marcadores_por_tier(base, cores, rainha=None):
    """{tier: marcador RGBA} a partir da caveira aprovada (bandana vermelha).
    cores = {"2": {"matiz": 120, "v": 0.85, "s": 1.0}, ...}; tier 1 é a arte aprovada sem mudança.
    rainha = marcador da Rainha (coroa dourada) ou None (aí usa a bandana dourada provisória de cores["rainha"])."""
    res = {1: base.convert("RGBA")}
    for t in (2, 3):
        c = cores[str(t)]
        res[t] = recolorir_bandana(base, c["matiz"], c.get("v", 1.0), c.get("s", 1.0))
    if rainha is not None:
        res["rainha"] = rainha.convert("RGBA")
    else:
        c = cores["rainha"]
        res["rainha"] = recolorir_bandana(base, c["matiz"], c.get("v", 1.0), c.get("s", 1.0))
    return res


def chave_tier(b):
    """Tier do boss (1, 2, 3 ou "rainha"); ValueError com o nome quando falta ou é inválido."""
    t = b.get("tier")
    if t not in TIERS:
        raise ValueError(f"o boss '{b.get('nome', '?')}' está sem tier válido (1, 2, 3 ou \"rainha\") em bosses.json")
    return t


def desenhar_legenda(im, cfg_leg, marcadores, cfg):
    """Legenda dos tiers: uma linha por grupo (marcador + rótulo). Devolve a região ocupada (x0, y0, x1, y1)."""
    d = ImageDraw.Draw(im)
    px = cfg_leg.get("marcador_px", cfg.get("marcador_px", 18))
    f = _fonte(cfg.get("fonte", "C:\\Windows\\Fonts\\segoeuib.ttf"), cfg_leg.get("tamanho_fonte", cfg.get("tamanho_fonte", 11)))
    sw = cfg.get("contorno_px", 2)
    x0, y0 = cfg_leg["origem"]
    passo = cfg_leg.get("passo", px + 4)
    caixa = [x0, y0, x0, y0]
    for i, (t, rotulo) in enumerate(cfg_leg["itens"]):
        t = t if t == "rainha" else int(t)
        mk = marcadores[t]
        mk = mk.resize((px, px), Image.LANCZOS) if mk.size != (px, px) else mk
        y = y0 + i * passo
        im.alpha_composite(mk, (x0, y))
        cor = tuple(cfg["cor_destaque"] if t == "rainha" else cfg["cor_texto"])
        bb = d.textbbox((x0 + px + 6, y + px // 2), rotulo, font=f, anchor="lm", stroke_width=sw)
        d.text((x0 + px + 6, y + px // 2), rotulo, font=f, anchor="lm", fill=cor, stroke_width=sw,
               stroke_fill=tuple(cfg["cor_contorno"]))
        caixa = [min(caixa[0], x0), min(caixa[1], y, bb[1]), max(caixa[2], bb[2]), max(caixa[3], y + px, bb[3])]
    return (max(0, caixa[0] - 1), max(0, caixa[1] - 1), min(im.width, caixa[2] + 1), min(im.height, caixa[3] + 1))


def desenhar_bosses(im, bosses, cfg, marcadores, proibidas=()):
    """Desenha marcador (do tier) + nome de cada boss. marcadores = {tier: RGBA} (ou um único marcador, para
    todos). Devolve (imagem, regiões alteradas, avisos, erro do ajuste)."""
    im = im.convert("RGBA").copy()
    M, erro = ajuste_afim([p["v4"] for p in bosses["pontos_ref"]], [p["nos"] for p in bosses["pontos_ref"]])
    avisos = []
    if erro > cfg.get("erro_max_px", 6):
        avisos.append(f"ajuste das posições com erro de {erro:.1f} px (> {cfg.get('erro_max_px', 6)})")
    px = cfg.get("marcador_px", 18)
    if not isinstance(marcadores, dict):
        marcadores = {t: marcadores for t in TIERS}
    mks = {t: (m.resize((px, px), Image.LANCZOS) if m.size != (px, px) else m) for t, m in marcadores.items()}
    f = _fonte(cfg.get("fonte", "C:\\Windows\\Fonts\\segoeuib.ttf"), cfg.get("tamanho_fonte", 11))
    sw = cfg.get("contorno_px", 2)
    regioes = []
    d = ImageDraw.Draw(im)
    for b in bosses["bosses"]:
        t = chave_tier(b)
        x, y = M @ np.array([b["x_v4"], b["y_v4"], 1.0])
        x, y = int(round(x)), int(round(y))
        mx, my = x - px // 2, y - px // 2
        im.alpha_composite(mks[t], (mx, my))
        regioes.append((mx, my, mx + px, my + px))
        cor = tuple(cfg["cor_destaque"] if t == "rainha" else cfg["cor_texto"])
        tx, ty = x + b.get("dx", 0), y + b.get("dy", cfg.get("dy_padrao", 13))
        bb = d.textbbox((tx, ty), b["nome"], font=f, anchor="mm", stroke_width=sw)
        bb = (bb[0], bb[1], bb[2], bb[3])
        if bb[0] < 0 or bb[1] < 0 or bb[2] > im.width or bb[3] > im.height:
            avisos.append(f"nome '{b['nome']}' sai do mapa")
        for z in proibidas:
            if bb[0] < z[2] and bb[2] > z[0] and bb[1] < z[3] and bb[3] > z[1]:
                avisos.append(f"nome '{b['nome']}' sobrepõe área protegida {z}")
        d.text((tx, ty), b["nome"], font=f, anchor="mm", fill=cor, stroke_width=sw,
               stroke_fill=tuple(cfg["cor_contorno"]))
        regioes.append((max(0, bb[0] - 1), max(0, bb[1] - 1), min(im.width, bb[2] + 1), min(im.height, bb[3] + 1)))
    return im, regioes, avisos, erro


def refinar_caveiras(im_v4, bosses, raio=8):
    """Ajusta x_v4/y_v4 de cada boss para o centro do marcador mais próximo no mapa da v4
    (centro de massa dos pixels muito escuros ou vermelhos saturados na vizinhança)."""
    px = np.asarray(im_v4.convert("RGB")).astype(int)
    lum = px.mean(2)
    verm = (px[..., 0] > 170) & (px[..., 1] < 80) & (px[..., 2] < 80)
    alvo = (lum < 45) | verm
    for b in bosses["bosses"]:
        x, y = int(b["x_v4"]), int(b["y_v4"])
        y0, y1, x0, x1 = max(0, y - raio), y + raio + 1, max(0, x - raio), x + raio + 1
        ys, xs = np.nonzero(alvo[y0:y1, x0:x1])
        if len(xs) >= 6:
            b["x_v4"], b["y_v4"] = round(float(xs.mean() + x0), 1), round(float(ys.mean() + y0), 1)
    return bosses


# ================================================================ prévias

def previa_materiais(imagens, ref_pck, destino):
    """Mosaico dos tiles trocados + 1 tile ampliado (nosso DXT1 x referência)."""
    if not imagens:
        return None
    ks = sorted(imagens)
    t = 128
    nums = [(int(k[-7:-5]), int(k[-5])) for k in ks]
    R, C = max(r for r, _ in nums) + 1, 8
    mos = Image.new("RGB", (C * t, R * t), (0, 0, 0))
    for k, (r, c) in zip(ks, nums):
        mos.paste(imagens[k].convert("RGB").resize((t, t)), (c * t, r * t))
    amostra = ks[len(ks) // 2]
    nosso = imagens[amostra].convert("RGB").crop((0, 0, 512, 512))
    folha = Image.new("RGB", (max(mos.width, 1024), mos.height + 530), (25, 25, 25))
    folha.paste(mos, (0, 0))
    folha.paste(nosso, (0, mos.height + 18))
    if ref_pck is not None and ref_pck.find(amostra):
        folha.paste(abrir(ref_pck.read_name(amostra)).convert("RGB").crop((0, 0, 512, 512)), (512, mos.height + 18))
    d = ImageDraw.Draw(folha)
    d.text((4, mos.height + 2), f"{amostra}: nosso (esq.) x referência (dir.)", fill="white")
    folha.save(destino, quality=88)
    return destino
