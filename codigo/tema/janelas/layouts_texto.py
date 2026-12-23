"""Layouts das janelas (XML do interfaces.pck): regras de texto, ajustes de controles e cópia do servidor."""
import re
import sys
import numpy as np
from PIL import Image
from tema_config import TEMA

# ================================================================ layouts (interfaces.pck)

def decodificar_xml(dados):
    """(texto, codificação, bom) preservando exatamente como o arquivo foi gravado."""
    for bom, enc in ((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"), (b"\xef\xbb\xbf", "utf-8")):
        if dados.startswith(bom):
            return dados[len(bom):].decode(enc), enc, bom
    for enc in ("utf-8", "gbk"):
        try:
            return dados.decode(enc), enc, b""
        except UnicodeDecodeError:
            pass
    raise ValueError("codificação desconhecida")


_RE_TEXT = re.compile(r"<Text\b[^>]*?/?>", re.S)


def _definir_attr(tag, nome, valor):
    pad = re.compile(r'(?<![A-Za-z])' + nome + r'="[^"]*"')
    if pad.search(tag):
        return pad.sub(f'{nome}="{valor}"', tag, count=1)
    fim = "/>" if tag.endswith("/>") else ">"
    return tag[: -len(fim)].rstrip() + f' {nome}="{valor}"' + fim


def aplicar_regra_texto(texto, regra):
    """Troca a cor (e liga o contorno) de cada <Text> cuja Color casa com a regra. Devolve (texto, n)."""
    cor_de = re.compile(r'(?<![A-Za-z])Color="' + re.escape(regra["cor_de"]) + '"')
    n = 0

    def troca(m):
        nonlocal n
        tag = m.group(0)
        if not cor_de.search(tag):
            return tag
        n += 1
        tag = _definir_attr(tag, "Color", regra["cor_para"])
        if regra.get("contorno"):
            tag = _definir_attr(tag, "Outline", "1")
            tag = _definir_attr(tag, "OutlineColor", regra["contorno"])
        return tag

    return _RE_TEXT.sub(troca, texto), n


def remover_controle(texto, nome_controle):
    """Remove o controle inteiro (<TIPO Name="..."> ... </TIPO> ou autofechado), com o recuo e a quebra
    de linha. Devolve (texto, n)."""
    pad = re.compile(r'[ \t]*<(\w+)\s+Name="' + re.escape(nome_controle) + r'"(?:[^>]*?/>|[^>]*>.*?</\1\s*>)'
                     r'[ \t]*(?:\r?\n)?', re.S)
    return pad.subn("", texto)


ATRIBUTOS_AJUSTAVEIS = ("x", "y", "Width", "Height", "Align", "TextOffsetY")


def _abertura_controle(nome_controle):
    return re.compile(r'<(\w+)\s+Name="' + re.escape(nome_controle) + r'"[^>]*?/?>', re.S)


def remendar_colunas(im, r, onde):
    """Cobre as colunas [x0, x1) com as colunas a partir de 'de' (mesmas linhas), com transição linear de 'suave'
    pixels nas duas emendas; com 'casar_bordas': k, o trecho copiado é corrigido para casar com as k colunas de
    fora em cada lado. Ex.: apagar um selo de uma barra de textura uniforme."""
    x0, x1 = r["colunas"]
    sx, s = r["de"], r.get("suave", 0)
    w = x1 - x0
    if not (0 <= x0 < x1 <= im.width and 0 <= sx and sx + w <= im.width and 0 <= s <= w // 2):
        sys.exit(f"texturas_derivadas: remendo {r} fora de {onde} ({im.width}x{im.height}); nada foi gravado.")
    a = np.asarray(im.convert("RGBA")).astype(np.float64)
    novo = a[:, sx:sx + w].copy()
    k = r.get("casar_bordas", 0)
    if k:
        # Diferença (por linha e canal) entre as k colunas logo fora do remendo e as k primeiras/últimas do trecho
        # copiado, distribuída linearmente pela largura: as emendas ficam sem degrau de brilho ou cor.
        if x0 - k < 0 or x1 + k > im.width:
            sys.exit(f"texturas_derivadas: remendo {r} sem {k} coluna(s) de cada lado em {onde}; nada foi gravado.")
        dl = a[:, x0 - k:x0].mean(axis=1) - novo[:, :k].mean(axis=1)
        dr = a[:, x1:x1 + k].mean(axis=1) - novo[:, -k:].mean(axis=1)
        t = np.linspace(0, 1, w)[None, :, None]
        novo += dl[:, None, :] * (1 - t) + dr[:, None, :] * t
    peso = np.ones(w)
    if s:
        rampa = (np.arange(s) + 1) / (s + 1)
        peso[:s], peso[-s:] = rampa, rampa[::-1]
    a[:, x0:x1] = novo * peso[None, :, None] + a[:, x0:x1] * (1 - peso[None, :, None])
    return Image.fromarray(np.clip(np.rint(a), 0, 255).astype(np.uint8), "RGBA")


def ajustar_controle(texto, nome_controle, atributos):
    """Muda só os atributos de posição/tamanho na tag de abertura do controle. Devolve (texto, n), onde n é o
    número de controles com esse Name (só ajusta quando n == 1)."""
    achados = list(_abertura_controle(nome_controle).finditer(texto))
    if len(achados) != 1:
        return texto, len(achados)
    m = achados[0]
    tag = m.group(0)
    for nome, valor in atributos.items():
        tag = _definir_attr(tag, nome, str(valor))
    return texto[:m.start()] + tag + texto[m.end():], 1


def _conferir_ajustes(nome_arquivo, ajustes):
    """Atributo permitido e valor inteiro; senão aborta sem gravar."""
    if not isinstance(ajustes, dict) or not ajustes:
        sys.exit(f"{nome_arquivo}: ajustar_controles precisa de {{controle: {{atributo: valor}}}}; nada foi gravado.")
    for ctl, attrs in ajustes.items():
        if not isinstance(attrs, dict) or not attrs:
            sys.exit(f"{nome_arquivo}: o ajuste do controle {ctl} está vazio; nada foi gravado.")
        for a, v in attrs.items():
            if a not in ATRIBUTOS_AJUSTAVEIS:
                sys.exit(f"{nome_arquivo}: o controle {ctl} pede o atributo {a}, fora de "
                         f"{', '.join(ATRIBUTOS_AJUSTAVEIS)}; nada foi gravado.")
            if isinstance(v, bool) or not isinstance(v, int):
                sys.exit(f"{nome_arquivo}: o controle {ctl} pede {a}={v!r}, que não é número inteiro; "
                         "nada foi gravado.")


def _bloco_controle(texto, nome_arquivo, ctl):
    """(início, fim) do controle inteiro (<TIPO Name="ctl"> ... </TIPO>); aborta se não houver exatamente um."""
    pad = re.compile(r'<(\w+)\s+Name="' + re.escape(ctl) + r'"(?:[^>]*?/>|[^>]*>.*?</\1\s*>)', re.S)
    achados = list(pad.finditer(texto))
    if len(achados) != 1:
        sys.exit(f"{nome_arquivo}: o controle {ctl} {'não existe' if not achados else f'aparece {len(achados)} vezes'} "
                 "no XML da base; nada foi gravado.")
    return achados[0].start(), achados[0].end()


def ajustar_texto_controle(texto, nome_arquivo, ctl, atributos):
    """Muda atributos do <Text .../> de um controle (cor, contorno). Devolve o texto."""
    i, f = _bloco_controle(texto, nome_arquivo, ctl)
    bloco = texto[i:f]
    m = re.search(r'<Text\b[^>]*?/>', bloco)
    if not m:
        sys.exit(f"{nome_arquivo}: o controle {ctl} não tem <Text>; nada foi gravado.")
    tag = m.group(0)
    for nome, valor in atributos.items():
        tag = _definir_attr(tag, nome, str(valor))
    return texto[:i] + bloco[:m.start()] + tag + bloco[m.end():] + texto[f:]


def trocar_imagens_controle(texto, nome_arquivo, ctl, imagens):
    """Troca o FileName de imagens do controle ({"NormalImage": "0ZiG\\..."}). Devolve o texto."""
    i, f = _bloco_controle(texto, nome_arquivo, ctl)
    bloco = texto[i:f]
    for tag, arquivo in imagens.items():
        pad = re.compile(r'(<' + re.escape(tag) + r'\s+FileName=")[^"]*(")')
        if (tag == "FrameOnHoverImage" and "<FrameOnHoverImage" not in bloco
                and bloco.startswith("<STILLIMAGEBUTTON ") and bloco.count("</Resource>") == 1):
            bloco = bloco.replace("</Resource>", f'<FrameOnHoverImage FileName="{arquivo}"/>\n\t\t</Resource>')
            continue
        if len(pad.findall(bloco)) != 1:
            sys.exit(f"{nome_arquivo}: o controle {ctl} não tem exatamente um {tag}; nada foi gravado.")
        bloco = pad.sub(lambda m: m.group(1) + arquivo + m.group(2), bloco)
    return texto[:i] + bloco + texto[f:]


_RE_ABERTURA_QUALQUER = re.compile(r'<(\w+)\s+Name="([^"]*)"([^>]*?)/?>', re.S)


def _retangulos_controles(texto):
    """[(nome, x, y, largura, altura)] dos controles com área, sem a janela (DIALOG) e sem os escondidos em -9999."""
    out = []
    for m in _RE_ABERTURA_QUALQUER.finditer(texto):
        if m.group(1).upper() == "DIALOG":
            continue

        def attr(a):
            r = re.search(r'(?<![A-Za-z])' + a + r'="(-?\d+)"', m.group(3))
            return int(r.group(1)) if r else 0
        x, y, w, h = attr("x"), attr("y"), attr("Width"), attr("Height")
        if x <= -900 or y <= -900 or w <= 0 or h <= 0:
            continue
        out.append((m.group(2), x, y, w, h))
    return out


def inserir_controles(texto, nome_arquivo, controles, fundo=()):
    """Inclui controles novos (cada um: lista das linhas do XML completo do controle, recuo relativo ao da janela)
    logo antes do </DIALOG>, com o recuo e a quebra de linha do arquivo. Aborta sem gravar se o Name já existe, se
    o trecho não é um controle só, se cobre outro controle visível (fora os de 'fundo') ou se não fica exatamente
    uma vez no resultado. Devolve (texto, n)."""
    if not isinstance(controles, list) or not controles:
        sys.exit(f"{nome_arquivo}: inserir_controles precisa de uma lista de controles; nada foi gravado.")
    quebra = "\r\n" if "\r\n" in texto else "\n"
    for linhas in controles:
        if not isinstance(linhas, list) or not linhas or not all(isinstance(s, str) for s in linhas):
            sys.exit(f"{nome_arquivo}: cada controle de inserir_controles é uma lista de linhas; nada foi gravado.")
        trecho = quebra.join("\t" + s for s in linhas)
        m = _RE_ABERTURA_QUALQUER.match(trecho.lstrip("\t"))
        if not m:
            sys.exit(f"{nome_arquivo}: o controle a incluir não começa com <TIPO Name=\"...\">; nada foi gravado.")
        ctl = m.group(2)
        bloco = re.compile(r'<(\w+)\s+Name="' + re.escape(ctl) + r'"(?:[^>]*?/>|[^>]*>.*?</\1\s*>)', re.S)
        inteiro = bloco.fullmatch(trecho.lstrip("\t"))
        if not inteiro or len(_RE_ABERTURA_QUALQUER.findall(trecho)) != 1:
            sys.exit(f"{nome_arquivo}: o trecho do controle {ctl} não é um controle completo e só um; "
                     "nada foi gravado.")
        if _abertura_controle(ctl).search(texto):
            sys.exit(f"{nome_arquivo}: o controle {ctl} a incluir já existe no XML da base; nada foi gravado.")
        novo = _retangulos_controles(trecho)
        if len(novo) != 1:
            sys.exit(f"{nome_arquivo}: o controle {ctl} a incluir precisa de x, y, Width e Height visíveis; "
                     "nada foi gravado.")
        _, x, y, w, h = novo[0]
        for outro, ox, oy, ow, oh in _retangulos_controles(texto):
            if outro in fundo:
                continue
            if x < ox + ow and ox < x + w and y < oy + oh and oy < y + h:
                sys.exit(f"{nome_arquivo}: o controle {ctl} a incluir cobre o controle {outro}; nada foi gravado.")
        fim = list(re.finditer(r'</DIALOG\s*>', texto, re.I))
        if len(fim) != 1:
            sys.exit(f"{nome_arquivo}: o XML não tem exatamente um </DIALOG>; nada foi gravado.")
        i = fim[0].start()
        texto = texto[:i] + trecho + quebra + texto[i:]
        if len(_abertura_controle(ctl).findall(texto)) != 1:
            sys.exit(f"{nome_arquivo}: o controle {ctl} não ficou exatamente uma vez no XML; nada foi gravado.")
    return texto, len(controles)


def _atributo_abertura(tag, nome):
    r = re.search(r'(?<![A-Za-z])' + nome + r'="([^"]*)"', tag)
    return r.group(1) if r else None


def copiar_do_servidor(texto, nome_arquivo, regra, texto_srv):
    """Copia da janela do servidor os controles (nomes, com * e ?) e os atributos da tag de abertura pedidos.
    Cada controle entra logo depois do irmão anterior do servidor que já existe na janela (a ordem é a de desenho),
    ou antes do </DIALOG>. "@janela" nos atributos é o próprio DIALOG. Aborta sem gravar quando o controle não existe
    no servidor, um nome sem curinga já existe na base ou o padrão não traz nada. Devolve (texto, n)."""
    import fnmatch
    if texto_srv is None:
        sys.exit(f"{nome_arquivo}: a regra do_servidor precisa da janela do servidor (monte com a origem); "
                 "nada foi gravado.")
    pedido = regra.get("controles", [])
    atributos = regra.get("atributos", {})
    if not pedido and not atributos:
        sys.exit(f"{nome_arquivo}: do_servidor sem controles nem atributos; nada foi gravado.")
    quebra = "\r\n" if "\r\n" in texto else "\n"
    irmaos = [(m.group(1), m.group(2)) for m in _RE_ABERTURA_QUALQUER.finditer(texto_srv)
              if m.group(1).upper() != "DIALOG"]
    nomes = [n for _, n in irmaos]
    existe = {m.group(2) for m in _RE_ABERTURA_QUALQUER.finditer(texto)}
    copiar = set()
    for padrao in pedido:
        casam = [n for n in nomes if fnmatch.fnmatchcase(n, padrao)]
        if not casam:
            sys.exit(f"{nome_arquivo}: o controle {padrao} não existe na janela do servidor; nada foi gravado.")
        if not any(c in padrao for c in "*?") and padrao in existe:
            sys.exit(f"{nome_arquivo}: o controle {padrao} já existe no XML da base; nada foi gravado.")
        novos = [n for n in casam if n not in existe]
        if not novos:
            sys.exit(f"{nome_arquivo}: o padrão {padrao} não traz nenhum controle novo; nada foi gravado.")
        copiar.update(novos)
    for i, nome in enumerate(nomes):
        if nome not in copiar:
            continue
        a, b = _bloco_controle(texto_srv, nome_arquivo, nome)
        bloco = texto_srv[a:b].replace("\r\n", "\n").replace("\n", quebra)
        for anterior in reversed(nomes[:i]):
            if _abertura_controle(anterior).search(texto):
                _, fim = _bloco_controle(texto, nome_arquivo, anterior)
                texto = texto[:fim] + quebra + "\t" + bloco + texto[fim:]
                break
        else:
            fim = list(re.finditer(r'</DIALOG\s*>', texto, re.I))
            if len(fim) != 1:
                sys.exit(f"{nome_arquivo}: o XML não tem exatamente um </DIALOG>; nada foi gravado.")
            texto = texto[:fim[0].start()] + "\t" + bloco + quebra + texto[fim[0].start():]
    total = len(copiar)
    for ctl, lista in atributos.items():
        def abertura(t):
            if ctl == "@janela":
                return list(re.finditer(r'<DIALOG\b[^>]*>', t))
            return list(_abertura_controle(ctl).finditer(t))
        daqui, de_la = abertura(texto), abertura(texto_srv)
        if len(daqui) != 1 or len(de_la) != 1:
            sys.exit(f"{nome_arquivo}: o controle {ctl} precisa existir uma vez na base e no servidor; "
                     "nada foi gravado.")
        tag = daqui[0].group(0)
        for a in lista:
            valor = _atributo_abertura(de_la[0].group(0), a)
            if valor is None:
                sys.exit(f"{nome_arquivo}: o controle {ctl} não tem {a} no servidor; nada foi gravado.")
            tag = _definir_attr(tag, a, valor)
            total += 1
        texto = texto[:daqui[0].start()] + tag + texto[daqui[0].end():]
    return texto, total


def aplicar_regra_layout(texto, regra, nome_arquivo, texto_srv=None):
    """Aplica uma regra do layout_texto (cor de texto, remoção, ajuste de posição/tamanho ou inclusão de controles,
    texto ou imagens de um controle). Devolve (texto, n)."""
    if "do_servidor" in regra:
        return copiar_do_servidor(texto, nome_arquivo, regra["do_servidor"], texto_srv)
    if "inserir_controles" in regra:
        return inserir_controles(texto, nome_arquivo, regra["inserir_controles"], regra.get("fundo", ()))
    if "texto_controles" in regra:
        for ctl, attrs in regra["texto_controles"].items():
            texto = ajustar_texto_controle(texto, nome_arquivo, ctl, attrs)
        return texto, sum(len(a) for a in regra["texto_controles"].values())
    if "imagens_controles" in regra:
        for ctl, imgs in regra["imagens_controles"].items():
            texto = trocar_imagens_controle(texto, nome_arquivo, ctl, imgs)
        return texto, sum(len(a) for a in regra["imagens_controles"].values())
    if "ajustar_controles" in regra:
        ajustes = regra["ajustar_controles"]
        _conferir_ajustes(nome_arquivo, ajustes)
        total = 0
        for ctl, attrs in ajustes.items():
            texto, n = ajustar_controle(texto, ctl, attrs)
            if n != 1:
                sys.exit(f"{nome_arquivo}: o controle {ctl} {'não existe' if not n else f'aparece {n} vezes'} "
                         "no XML da base; nada foi gravado.")
            tag = _abertura_controle(ctl).search(texto).group(0)
            for a, v in attrs.items():
                lido = re.search(r'(?<![A-Za-z])' + a + r'="([^"]*)"', tag)
                if not lido or lido.group(1) != str(v):
                    sys.exit(f"{nome_arquivo}: o controle {ctl} não ficou com {a}={v}; nada foi gravado.")
            total += len(attrs)
        return texto, total
    if "remover_controles" in regra:
        total = 0
        for ctl in regra["remover_controles"]:
            texto, n = remover_controle(texto, ctl)
            if n != 1:
                sys.exit(f"{nome_arquivo}: o controle {ctl} {'não existe' if not n else f'aparece {n} vezes'} "
                         "no XML da base; nada foi gravado.")
            total += n
        return texto, total
    return aplicar_regra_texto(texto, regra)


# regras do layout_texto que mexem em posição, controles ou imagens: são do desenho de uma janela, não de texto
_REGRAS_DE_DESENHO = ("do_servidor", "inserir_controles", "ajustar_controles", "remover_controles", "imagens_controles",
                      "texto_controles")


def montar_layouts(base_if, srv_if=None, so_texto=False):
    """{nome_minúsculo: bytes} dos XML alterados conforme tema.json -> layout_texto, e relatório."""
    import fnmatch
    novos, relatorio = {}, []
    regras = TEMA.get("layout_texto", [])
    if so_texto:
        regras = [r for r in regras if not any(k in r for k in _REGRAS_DE_DESENHO)]
    for e in base_if.entries:
        nome = base_if.name(e)
        aplicaveis = [r for r in regras if fnmatch.fnmatch(nome, r["arquivos"].lower())]
        if not aplicaveis:
            continue
        dados = base_if.read(e)
        texto, enc, bom = decodificar_xml(dados)
        texto_srv = None
        if srv_if and any("do_servidor" in r for r in aplicaveis):
            es = srv_if.find(nome)
            if es is None:
                sys.exit(f"{nome}: a janela não existe no interfaces.pck do servidor; nada foi gravado.")
            texto_srv = decodificar_xml(srv_if.read(es))[0]
        total = 0
        for r in aplicaveis:
            texto, n = aplicar_regra_layout(texto, r, nome, texto_srv)
            total += n
        if not total:
            continue
        novo = bom + texto.encode(enc)
        # releitura: mesma codificação e mesmo texto
        texto2, enc2, bom2 = decodificar_xml(novo)
        if (texto2, enc2, bom2) != (texto, enc, bom):
            sys.exit(f"{nome}: o XML ajustado não relê igual; nada foi gravado.")
        novos[nome] = novo
        relatorio.append((nome, total))
    return novos, relatorio


def conferir_xml(dados):
    decodificar_xml(dados)
