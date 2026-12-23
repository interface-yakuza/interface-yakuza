"""Recoloração para o vermelho do clã (tema.json -> cores_cla), v1.2.1.

Só a cor muda: nos pixels cuja cor cai numa das faixas de origem da peça (dourado, verde, azul), o matiz vai para o
vermelho alvo do grupo e a saturação é multiplicada pelo ganho; o valor (brilho) e o alfa ficam iguais. Pixels
neutros (preto, cinza, branco), vermelhos e de outras cores não mudam. Nas bordas das faixas e perto do limiar de
saturação a troca é gradual, para não criar degraus.

Uma peça só é recolorida se estiver em cores_cla.aprovadas com a mesma impressão digital (SHA-256 da origem e dos
parâmetros). Se a origem mudar (atualização do servidor) ou um parâmetro mudar, ela volta para a prancha.
"""
import hashlib
import io
import json
import os
import re
import shutil
import struct

import numpy as np
from PIL import Image

B = chr(92)
CLASSES = ("dourado", "verde", "azul")


class CoresErro(Exception):
    pass


# ================================================================ troca de matiz

def _hsv(rgb):
    """rgb float [0,1] (..., 3) -> h em graus [0,360), s, v."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    v = rgb.max(-1)
    c = v - rgb.min(-1)
    s = np.where(v > 0, c / np.where(v > 0, v, 1), 0)
    cc = np.where(c > 0, c, 1)
    h = np.where(v == r, ((g - b) / cc) % 6, np.where(v == g, (b - r) / cc + 2, (r - g) / cc + 4))
    h = np.where(c > 0, h * 60.0, 0.0)
    return h % 360, s, v


def _rgb(h, s, v):
    h = (h % 360) / 60.0
    i = np.floor(h)
    f = h - i
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    i = i.astype(int) % 6
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], -1)


def _peso_faixa(h, a, b, rampa):
    """1 dentro de [a, b] graus, cai linearmente até 0 a 'rampa' graus fora."""
    fora = np.maximum(a - h, h - b)
    if rampa <= 0:
        return (fora <= 0).astype(float)
    return np.clip(1 - fora / rampa, 0, 1)


def parametros(cfg, peca):
    """Parâmetros efetivos de uma peça (os que entram na impressão digital)."""
    grupo = peca.get("grupo", "detalhes")
    alvo = dict(cfg["alvo"][grupo])
    alvo.update(peca.get("alvo") or {})
    if "ganho_saturacao" in peca:
        alvo["ganho_saturacao"] = peca["ganho_saturacao"]
    faixas = {c: list(peca.get("faixas_graus", {}).get(c) or cfg["faixas"][c]) for c in peca["faixas"]}
    return {"faixas": faixas, "rampa_graus": peca.get("rampa_graus", cfg["rampa_graus"]),
            "saturacao_min": peca.get("saturacao_min", cfg["saturacao_min"]),
            "matiz": alvo["matiz"], "saturacao": alvo["saturacao"],
            "ganho_saturacao": alvo.get("ganho_saturacao", 1.0)}


def recolorir_rgb(rgb, p):
    """rgb uint8 (..., 3) -> uint8 (..., 3) com a troca de matiz da peça."""
    x = rgb.astype(np.float64) / 255.0
    h, s, v = _hsv(x)
    peso = np.zeros_like(h)
    for a, b in p["faixas"].values():
        peso = np.maximum(peso, _peso_faixa(h, a, b, p["rampa_graus"]))
    smin = p["saturacao_min"]
    peso *= np.clip((s - smin * 0.5) / (smin * 0.5), 0, 1) if smin > 0 else 1
    s2 = np.clip(s * p["ganho_saturacao"], 0, 1)
    novo = _rgb(np.full_like(h, p["matiz"]), s2, v)
    y = x * (1 - peso[..., None]) + novo * peso[..., None]
    return np.clip(np.rint(y * 255), 0, 255).astype(np.uint8)


def recolorir(im, p):
    """Imagem -> imagem RGBA do mesmo tamanho; alfa intacto."""
    im = im.convert("RGBA")
    a = np.asarray(im)
    rgb = recolorir_rgb(a[..., :3], p)
    return Image.fromarray(np.dstack([rgb, a[..., 3]]), "RGBA")


def recolorir_cor(cor, cfg):
    """'r,g,b,a' de um layout -> 'r,g,b,a' recolorido com o alvo dos textos (todas as faixas)."""
    r, g, b, a = (int(x) for x in cor.split(","))
    p = parametros(cfg, {"grupo": cfg.get("textos_alvo", "detalhes"), "faixas": list(CLASSES)})
    nr, ng, nb = recolorir_rgb(np.array([[r, g, b]], np.uint8), p)[0]
    return f"{nr},{ng},{nb},{a}"


# ================================================================ formatos

def _dds_info(d):
    if d[:4] != b"DDS ":
        raise CoresErro("não é DDS")
    h, w = struct.unpack_from("<II", d, 12)
    mips, = struct.unpack_from("<I", d, 28)
    four = d[84:88]
    return w, h, max(1, mips), four, struct.unpack_from("<I", d, 80)[0]


def _dds_nivel(im, formato):
    buf = io.BytesIO()
    im.save(buf, "DDS", pixel_format=formato)
    return buf.getvalue()


def gravar_dds(im, original):
    """DDS no formato do original (DXT1/3/5 ou sem compressão) com a mesma quantidade de mipmaps, todos refeitos."""
    w, h, mips, four, flags = _dds_info(original)
    if im.size != (w, h):
        raise CoresErro(f"tamanho {im.size} diferente do DDS {w}x{h}")
    formato = four.decode("ascii", "replace") if flags & 0x4 else None
    if formato not in ("DXT1", "DXT3", "DXT5", None):
        raise CoresErro(f"DDS com formato não suportado: {four!r}")
    im = im.convert("RGBA")
    if formato is None:
        niveis = [im.resize((max(1, w >> i), max(1, h >> i)), Image.LANCZOS) if i else im for i in range(mips)]
        corpo = b"".join(n.tobytes("raw", "BGRA") for n in niveis)
        head = bytearray(128)
        head[:4] = b"DDS "
        struct.pack_into("<IIIIIII", head, 4, 124, 0x100F | (0x20000 if mips > 1 else 0), h, w, w * 4, 0, mips)
        struct.pack_into("<IIIIIIII", head, 76, 32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
        struct.pack_into("<I", head, 108, 0x1000 | (0x400008 if mips > 1 else 0))
        return bytes(head) + corpo
    primeiro = _dds_nivel(im, formato)
    head = bytearray(primeiro[:128])
    corpo = [primeiro[128:]]
    for i in range(1, mips):
        n = im.resize((max(1, w >> i), max(1, h >> i)), Image.LANCZOS)
        corpo.append(_dds_nivel(n, formato)[128:])
    if mips > 1:
        fl, = struct.unpack_from("<I", head, 8)
        struct.pack_into("<I", head, 8, fl | 0x20000)
        struct.pack_into("<I", head, 28, mips)
        caps, = struct.unpack_from("<I", head, 108)
        struct.pack_into("<I", head, 108, caps | 0x400008)
    return bytes(head) + b"".join(corpo)


def gravar_tga(im, original):
    """TGA sem RLE, 32 ou 24 bits como o original, com a mesma origem (topo/base)."""
    bpp, topo = original[16], bool(original[17] & 0x20)
    w, h = im.size
    if bpp == 32:
        modo, desc, im = "BGRA", 8, im.convert("RGBA")
    else:
        modo, desc, bpp, im = "BGR", 0, 24, im.convert("RGB")
    if not topo:
        im = im.transpose(Image.FLIP_TOP_BOTTOM)
    head = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, w, h, bpp, desc | (0x20 if topo else 0))
    return head + im.tobytes("raw", modo)


def gravar_como(im, original):
    """Grava im no formato do arquivo original."""
    if original[:4] == b"DDS ":
        return gravar_dds(im, original)
    if original[:2] == b"BM":
        o = Image.open(io.BytesIO(original))
        buf = io.BytesIO()
        im.convert(o.mode if o.mode in ("RGB", "RGBA") else "RGB").save(buf, "BMP")
        return buf.getvalue()
    if original[:8] == b"\x89PNG\r\n\x1a\n":
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        return buf.getvalue()
    return gravar_tga(im, original)


def abrir(dados):
    im = Image.open(io.BytesIO(dados))
    im.load()
    return im


# ================================================================ impressão digital e aplicação

def impressao(origem, p):
    h = hashlib.sha256(origem)
    h.update(json.dumps(p, sort_keys=True).encode())
    return h.hexdigest()


def _nome_real(pacote, caminho):
    alvo = caminho.lower()
    if hasattr(pacote, "find"):  # Pck e Mescla guardam os nomes em minúsculas
        return alvo if pacote.find(alvo) is not None else None
    for n in pacote.names():
        if n.lower() == alvo:
            return n
    return None


def janelas_por_textura(inter, com_version01=False):
    """{textura (minúscula, sem 'surfaces\\'): [janelas]} a partir dos XML do interfaces.pck."""
    uso = {}
    for n in inter.names():
        lo = n.lower()
        if not lo.endswith(".xml") or (lo.startswith("interfaces" + B + "version01") and not com_version01):
            continue
        t = _texto_xml(inter.read_name(n))[0]
        for m in re.finditer(r'FileName\s*=\s*"([^"]+)"', t):
            uso.setdefault(m.group(1).lower().replace("/", B), set()).add(lo.rsplit(B, 1)[-1][:-4])
    return {k: sorted(v) for k, v in uso.items()}


def preparar(surf, cfg):
    """[(peça, nome real, origem, parâmetros, impressão)] — aborta se alguma peça listada não existir."""
    faltam, itens = [], []
    for peca in cfg.get("pecas", []):
        nome = _nome_real(surf, peca["caminho"])
        if nome is None:
            faltam.append(peca["caminho"])
            continue
        origem = surf.read_name(nome)
        p = parametros(cfg, peca)
        itens.append((peca, nome, origem, p, impressao(origem, p)))
    if faltam:
        raise CoresErro("peças listadas em cores_cla não existem no pacote: " + ", ".join(faltam))
    return itens


PASTA_ORIGINAIS = "0ZiG" + B + "original"  # cópias das peças originais para as janelas preservadas


def layouts_preservados(inter, cfg):
    """{nome do layout no pacote: janela} das janelas que ficam inteiras com as cores originais (interfaces\\,
    version01\\ e faces\\, como os .dcf do jogo as carregam). Aborta se uma janela listada não existir."""
    return _achar_layouts(inter, (cfg.get("preservar_layouts") or {}).get("layouts", []), "preservar_layouts")


def alvos_preservacao(inter, cfg):
    """{nome do layout: (janela, texturas ou None)}: None = todas as peças recoloridas da janela voltam ao original;
    um conjunto = só essas (preservar_layouts.imagens, ex.: os botões de uma janela que fica vermelha)."""
    pl = cfg.get("preservar_layouts") or {}
    alvos = {n: (j, None) for n, j in layouts_preservados(inter, cfg).items()}
    lista = {_tex(p["caminho"].lower()) for p in cfg.get("pecas", [])}
    for item in pl.get("imagens", []):
        texs = {t.lower().replace("/", B) for t in item["texturas"]}
        fora = sorted(texs - lista)
        if fora:
            raise CoresErro("preservar_layouts.imagens cita texturas fora de cores_cla.pecas: " + ", ".join(fora))
        for n, j in _achar_layouts(inter, item["layouts"], "preservar_layouts.imagens").items():
            if n in alvos and alvos[n][1] is None:
                raise CoresErro(f"a janela {j} está inteira em preservar_layouts e também em preservar_layouts.imagens")
            alvos[n] = (j, (alvos[n][1] if n in alvos else set()) | texs)
    return alvos


def _achar_layouts(inter, nomes, onde):
    lista = {j.lower() for j in nomes}
    achados = {}
    for n in inter.names():
        lo = n.lower()
        if not lo.endswith(".xml"):
            continue
        partes = lo.split(B)  # interfaces[\version01][\faces]\janela.xml
        if partes[0] != "interfaces" or partes[1:-1] not in ([], ["version01"], ["faces"], ["version01", "faces"]):
            continue
        if partes[-1][:-4] in lista:
            achados[n] = partes[-1][:-4]
    faltam = sorted(lista - set(achados.values()))
    if faltam:
        raise CoresErro(f"janelas de cores_cla.{onde} não existem: " + ", ".join(faltam))
    return achados


def _tex(chave):
    return chave.split(B, 1)[1] if chave.startswith("surfaces" + B) else chave


def checar_preservadas(inter, cfg, uso_todos=None):
    """Aborta se uma peça ou cor de texto da lista só aparece nas janelas preservadas (tem que sair da lista)."""
    pres = set(layouts_preservados(inter, cfg).values())
    if not pres:
        return pres
    uso_todos = janelas_por_textura(inter, True) if uso_todos is None else uso_todos
    so = [p["caminho"] for p in cfg.get("pecas", [])
          if uso_todos.get(_tex(p["caminho"].lower())) and set(uso_todos[_tex(p["caminho"].lower())]) <= pres]
    if so:
        raise CoresErro("peças de cores_cla só aparecem em janelas preservadas (tire da lista): " + ", ".join(so))
    txt = sorted({t["layout"] for t in cfg.get("textos", []) if t["layout"].lower().rsplit(B, 1)[-1][:-4] in pres})
    if txt:
        raise CoresErro("cores_cla.textos em janelas preservadas (tire da lista): " + ", ".join(txt))
    return pres


def preservar_originais(surf, inter, cfg, originais):
    """Nas janelas preservadas, troca o FileName das peças recoloridas por uma cópia da original.
    originais: {textura (minúscula): (nome real, bytes da origem)}. Devolve (cópias, layouts alterados)."""
    alvo = alvos_preservacao(inter, cfg)
    copias, alterados = {}, []
    for nome in sorted(alvo):
        txt, cod = _texto_xml(inter.read_name(nome))
        janela, so = alvo[nome]

        def troca(m):
            arq = m.group(2)
            tex = arq.lower().replace("/", B)
            # O desenho transplantado pode já apontar para a cópia, sem outra referência ao arquivo de origem.
            prefixo = PASTA_ORIGINAIS.lower() + B
            if tex.startswith(prefixo):
                original = tex[len(prefixo):]
                if original in originais and (so is None or original in so):
                    copias.setdefault(original, set()).add(janela)
                return m.group(0)
            if tex not in originais or (so is not None and tex not in so):
                return m.group(0)
            copias.setdefault(tex, set()).add(janela)
            return m.group(1) + PASTA_ORIGINAIS + B + arq.replace("/", B) + m.group(3)
        novo = re.sub(r'(FileName\s*=\s*")([^"]+)(")', troca, txt)
        if novo != txt:
            inter.definir(nome, novo.encode("utf-16") if cod == "utf-16" else novo.encode("utf-8"))
            alterados.append(nome)
    for tex in copias:
        nome_real, origem = originais[tex]
        surf.definir("surfaces" + B + PASTA_ORIGINAIS.lower() + B + tex, origem)
    return ([{"textura": t, "copia": "surfaces" + B + PASTA_ORIGINAIS + B + t, "janelas": sorted(j)}
             for t, j in sorted(copias.items())], alterados)


def aplicar(surf, inter, cfg, uso=None):
    """Recolore as peças aprovadas e troca as cores de texto; nas janelas preservadas, as peças recoloridas são
    trocadas por cópias das originais. Devolve o relatório (dict)."""
    aprovadas = cfg.get("aprovadas") or {}
    uso = janelas_por_textura(inter) if uso is None else uso
    checar_preservadas(inter, cfg)
    rel = {"pecas": [], "recusadas": [], "textos": [], "janelas_novas": []}
    originais = {}
    for peca, nome, origem, p, imp in preparar(surf, cfg):
        chave = peca["caminho"].lower()
        if aprovadas.get(chave) != imp:
            rel["recusadas"].append({"caminho": peca["caminho"], "elemento": peca["elemento"],
                                     "motivo": "origem ou parâmetros mudaram" if chave in aprovadas else "não aprovada"})
            continue
        nova = gravar_como(recolorir(abrir(origem), p), origem)
        surf.definir(nome, nova)
        tex = _tex(chave)
        originais[tex] = (nome, origem)
        rel["pecas"].append({"caminho": peca["caminho"], "elemento": peca["elemento"],
                             "sha256_origem": hashlib.sha256(origem).hexdigest(),
                             "sha256_recolorida": hashlib.sha256(nova).hexdigest(), "janelas": uso.get(tex, [])})
    rel["preservadas"], rel["layouts_preservados"] = preservar_originais(surf, inter, cfg, originais)
    if cfg.get("textos"):
        checar_textos(inter, cfg)
        if aprovadas.get(CHAVE_TEXTOS) == impressao_textos(cfg):
            rel["textos"] = aplicar_textos(inter, cfg)
        else:
            rel["recusadas"].append({"caminho": CHAVE_TEXTOS, "elemento": "Cores de texto dos layouts",
                                     "motivo": "lista ou alvo mudaram" if CHAVE_TEXTOS in aprovadas else "não aprovada"})
    rel["nao_alteraveis"] = list(cfg.get("nao_alteraveis", []))
    return rel


CHAVE_TEXTOS = "textos"


def impressao_textos(cfg):
    p = parametros(cfg, {"grupo": cfg.get("textos_alvo", "detalhes"), "faixas": list(CLASSES)})
    return impressao(json.dumps(cfg.get("textos", []), sort_keys=True).encode(), p)


def _texto_xml(b):
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16"), "utf-16"
    return b.decode("utf-8", "replace"), "utf-8"


def checar_textos(inter, cfg):
    """Aborta se um layout ou controle de cores_cla.textos não existe (aprovado ou não)."""
    for t in cfg.get("textos", []):
        nome = _nome_real(inter, t["layout"])
        if nome is None:
            raise CoresErro(f"layout de cores_cla.textos não existe: {t['layout']}")
        if t["controle"] != "*" and not re.search(r'<\w+\s+Name="' + re.escape(t["controle"]) + r'"',
                                                  _texto_xml(inter.read_name(nome))[0]):
            raise CoresErro(f"controle {t['controle']} não existe em {t['layout']}")


def aplicar_textos(inter, cfg):
    """Troca as cores de texto listadas (Color, TextLowerColor...) nos XML; '*' = todos os controles da janela."""
    por_layout = {}
    for t in cfg.get("textos", []):
        por_layout.setdefault(t["layout"], []).append(t)
    feitos = []
    for layout, lista in por_layout.items():
        nome = _nome_real(inter, layout)
        if nome is None:
            raise CoresErro(f"layout de cores_cla.textos não existe: {layout}")
        txt, cod = _texto_xml(inter.read_name(nome))
        trocas = 0
        for t in lista:
            if t["controle"] == "*":
                blocos = [(0, len(txt))]
            else:
                m = re.search(r'<(\w+)\s+Name="' + re.escape(t["controle"]) + r'"', txt)
                if not m:
                    raise CoresErro(f"controle {t['controle']} não existe em {layout}")
                fim = txt.find("</" + m.group(1) + ">", m.end())
                blocos = [(m.start(), fim if fim > 0 else len(txt))]
            for a, b in blocos:
                trecho = txt[a:b]
                novo = re.sub(r'(<Text\b[^>]*?\b' + re.escape(t["atributo"]) + r'=")(\d+,\d+,\d+,\d+)(")',
                              lambda m: m.group(1) + recolorir_cor(m.group(2), cfg) + m.group(3), trecho)
                if novo != trecho:
                    trocas += sum(1 for x, y in zip(re.findall(r'\d+,\d+,\d+,\d+', trecho),
                                                   re.findall(r'\d+,\d+,\d+,\d+', novo)) if x != y)
                    txt = txt[:a] + novo + txt[b:]
        if trocas:
            dados = txt.encode("utf-16") if cod == "utf-16" else txt.encode("utf-8")
            inter.definir(nome, dados)
        feitos.append({"layout": layout, "cores_trocadas": trocas})
    return feitos


def aprovar(surf, cfg, caminhos=None):
    """Grava em cfg['aprovadas'] a impressão digital atual das peças (todas, ou só as dos caminhos dados)."""
    alvo = {c.lower() for c in caminhos} if caminhos else None
    n = 0
    for peca, _nome, _origem, _p, imp in preparar(surf, cfg):
        if alvo is None or peca["caminho"].lower() in alvo:
            cfg.setdefault("aprovadas", {})[peca["caminho"].lower()] = imp
            n += 1
    if cfg.get("textos") and (alvo is None or CHAVE_TEXTOS in alvo):
        cfg.setdefault("aprovadas", {})[CHAVE_TEXTOS] = impressao_textos(cfg)
        n += 1
    return n


# ================================================================ origens guardadas, prancha e aprovação

class Origens:
    """Pacote só de leitura com as origens das peças guardadas pela última montagem (saida\\cores_cla_origens)."""

    def __init__(self, pasta):
        idx = os.path.join(pasta, "indice.json")
        if not os.path.isfile(idx):
            raise CoresErro(f"sem as origens da última montagem em {pasta}; rode o empacotar primeiro")
        with open(idx, encoding="utf-8") as f:
            self.indice = json.load(f)
        self.pasta = pasta
        jan = os.path.join(pasta, "janelas.json")
        self.janelas = json.load(open(jan, encoding="utf-8")) if os.path.isfile(jan) else {}

    def names(self):
        return list(self.indice)

    def find(self, nome):
        return nome.lower() if nome.lower() in self.indice else None

    def read_name(self, nome):
        with open(os.path.join(self.pasta, self.indice[nome.lower()]), "rb") as f:
            return f.read()


def guardar_origens(surf, cfg, pasta, uso=None):
    """Copia a versão de cada peça listada que iria para o pacote (antes da recoloração), para a prancha e a
    aprovação. Troca a pasta inteira de uma vez."""
    tmp = pasta + ".novo"
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp)
    indice = {}
    for peca in cfg.get("pecas", []):
        nome = _nome_real(surf, peca["caminho"])
        if nome is None:
            continue  # o aplicar aborta dizendo o caminho
        d = surf.read_name(nome)
        h = hashlib.sha256(d).hexdigest()
        with open(os.path.join(tmp, h), "wb") as f:
            f.write(d)
        indice[peca["caminho"].lower()] = h
    with open(os.path.join(tmp, "indice.json"), "w", encoding="utf-8") as f:
        json.dump(indice, f, ensure_ascii=False, indent=1)
    uso = uso or {}
    janelas = {c: uso.get(c.split(B, 1)[-1], []) for c in indice}
    with open(os.path.join(tmp, "janelas.json"), "w", encoding="utf-8") as f:
        json.dump(janelas, f, ensure_ascii=False, indent=1)
    if os.path.exists(pasta):
        shutil.rmtree(pasta)
    os.replace(tmp, pasta)


def _fundo_xadrez(w, h, lado=6):
    a = (np.indices((h, w)).sum(0) // lado) % 2
    v = np.where(a[..., None], 70, 50).astype(np.uint8)
    return Image.fromarray(np.dstack([v, v, v, np.full((h, w, 1), 255, np.uint8)]), "RGBA")


def prancha(origens, cfg, destino, grupos=None, titulo=""):
    """Antes e depois de cada peça, agrupada pelo elemento; peças pequenas ampliadas; contagem de janelas e se
    a peça já está aprovada. Devolve a quantidade de peças desenhadas."""
    from PIL import ImageDraw, ImageFont
    try:
        fonte = ImageFont.truetype("msyh.ttc", 12)  # nomes dos arquivos em chinês
        fonte_t = ImageFont.truetype("msyhbd.ttc", 15)
    except OSError:
        fonte = fonte_t = ImageFont.load_default()
    aprovadas = cfg.get("aprovadas") or {}
    uso = getattr(origens, "janelas", {})
    por_elemento = {}
    for peca in cfg.get("pecas", []):
        if grupos and peca.get("grupo", "detalhes") not in grupos:
            continue
        if origens.find(peca["caminho"]) is None:
            continue
        por_elemento.setdefault(peca["elemento"], []).append(peca)
    cel_w, cel_h, cols, margem = 300, 0, 4, 10
    linhas = []  # (tipo, conteúdo)
    for elemento, pecas in por_elemento.items():
        linhas.append(("titulo", elemento))
        for i in range(0, len(pecas), cols):
            linhas.append(("pecas", pecas[i:i + cols]))
    if cfg.get("textos") and (not grupos or cfg.get("textos_alvo", "detalhes") in grupos):
        linhas.append(("titulo", "Cores de texto dos layouts"))
        linhas.append(("textos", None))
    alturas = []
    imgs = {}
    for tipo, cont in linhas:
        if tipo == "titulo":
            alturas.append(30)
        elif tipo == "textos":
            alturas.append(40)
        else:
            h = 0
            for peca in cont:
                orig = abrir(origens.read_name(peca["caminho"])).convert("RGBA")
                nova = recolorir(orig, parametros(cfg, peca))
                esc = max(1, min(4, 64 // max(1, min(orig.size))))
                lim = (cel_w // 2 - 12)
                if orig.width * esc > lim:
                    esc = max(1, lim // max(1, orig.width))
                if orig.width * esc > lim or orig.height * esc > 160:
                    f = min(lim / orig.width, 160 / orig.height)
                    tam = (max(1, int(orig.width * f)), max(1, int(orig.height * f)))
                else:
                    tam = (orig.width * esc, orig.height * esc)
                imgs[peca["caminho"]] = (orig.resize(tam, Image.NEAREST), nova.resize(tam, Image.NEAREST), orig.size)
                h = max(h, tam[1] + 38)
            alturas.append(h)
    W = cols * cel_w + 2 * margem
    H = sum(alturas) + 2 * margem + 40
    folha = Image.new("RGBA", (W, H), (28, 28, 30, 255))
    d = ImageDraw.Draw(folha)
    d.text((margem, margem), titulo or "Cores do clã: antes | depois", fill=(255, 255, 255), font=fonte_t)
    y = margem + 40
    for (tipo, cont), alt in zip(linhas, alturas):
        if tipo == "titulo":
            d.text((margem, y + 6), cont, fill=(255, 210, 120), font=fonte_t)
            d.line((margem, y + 26, W - margem, y + 26), fill=(80, 80, 80))
        elif tipo == "textos":
            x = margem
            vistas = []
            for t in cfg["textos"]:
                vistas.append(t)
            exemplo = ["255,211,104,255", "255,203,74,255", "244,194,114,255", "210,182,85,255", "255,238,181,255"]
            for c in exemplo:
                a = tuple(int(v) for v in c.split(",")[:3])
                b = tuple(int(v) for v in recolorir_cor(c, cfg).split(",")[:3])
                d.rectangle((x, y + 4, x + 110, y + 34), fill=(20, 20, 20))
                d.text((x + 6, y + 10), "Texto", fill=a, font=fonte_t)
                d.text((x + 56, y + 10), "Texto", fill=b, font=fonte_t)
                x += 120
            d.text((x + 6, y + 12), f"{len(vistas)} entrada(s) em cores_cla.textos"
                   + ("" if aprovadas.get(CHAVE_TEXTOS) else "  (não aprovadas)"), fill=(200, 200, 200), font=fonte)
        else:
            for i, peca in enumerate(cont):
                a, b, tam_orig = imgs[peca["caminho"]]
                x0 = margem + i * cel_w
                fundo = _fundo_xadrez(a.width * 2 + 8, a.height)
                folha.alpha_composite(fundo, (x0, y))
                folha.alpha_composite(a, (x0, y))
                folha.alpha_composite(b, (x0 + a.width + 8, y))
                nome = peca["caminho"].rsplit(B, 1)[-1]
                n_jan = len(uso.get(peca["caminho"].lower(), []))
                ok = "" if aprovadas.get(peca["caminho"].lower()) else " *"
                d.text((x0, y + a.height + 3), f"{nome[-30:]}{ok}", fill=(220, 220, 220), font=fonte)
                d.text((x0, y + a.height + 18), f"{tam_orig[0]}x{tam_orig[1]}  {n_jan} janela(s)  "
                       f"{'/'.join(peca['faixas'])}", fill=(150, 150, 150), font=fonte)
        y += alt
    folha.convert("RGB").save(destino)
    return sum(len(v) for v in por_elemento.values())
