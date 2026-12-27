"""Prévia das janelas a partir dos pacotes e página do inventário de traduções (saida\\traducoes\\inventario).

A prévia é aproximada: usa Arial no lugar da fonte do jogo e não sabe o que o executável escreve com a janela aberta."""
import datetime
import hashlib
import html
import io
import json
import os
import re
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

import traducoes as TD
import transplante as TP

VERSAO_DESENHO = "1"  # mude ao alterar o desenho: refaz todas as prévias
MODELO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inventario.html")
FIGURA = re.compile(r'<(?:FrameImage|FrameUpImage|NormalImage|UpImage|Image)\b[^>]*?FileName="([^"]+)"', re.I)
MAIOR = (1200, 900)


def _num(a, k, padrao=0):
    try:
        return int(a.get(k, padrao))
    except ValueError:
        return padrao


def ler_janela(xml):
    """((largura, altura), [(tag, atributos, retângulo, atributos do texto, imagem)]) do que fica à vista."""
    raiz, partes, _ = TP.filhos(xml)
    at = TP._abertura(raiz.group())[1]
    tam, itens = (_num(at, "Width"), _num(at, "Height")), []
    for i, f in partes:
        b = xml[i:f]
        tag, a, _ = TP._abertura(b)
        r = (0, 0, *tam) if tag == "Resource" else tuple(_num(a, k) for k in ("x", "y", "Width", "Height"))
        if TP.escondido(a) or any(lado and c >= lado for c, lado in zip(r, tam)):
            continue
        t, im = re.search(r"<Text\b[^>]*>", b), FIGURA.search(b)
        itens.append((tag, a, r, dict(TP._ATR.findall(t[0])) if t else {}, im[1] if im else ""))
    return tam, itens


@lru_cache(maxsize=60)
def fonte(tamanho, negrito):
    return ImageFont.truetype("arialbd.ttf" if negrito else "arial.ttf", tamanho)


def largura_do_texto(texto, tamanho, negrito):
    return max(fonte(round(tamanho * 1.25), negrito).getlength(x) for x in TD.limpar(texto).split("\n"))


def nome_da_arte(arquivo):
    return "surfaces\\" + re.sub(r"[\\/]+", r"\\", arquivo.lower()).lstrip("\\")


def quebrar(s, larg, alt, t, negrito, folga=1.0):
    """Linhas de um texto, quebrado pela largura do controle, como o jogo."""
    linhas = []
    for paragrafo in s.split("\n"):
        atual = ""
        for palavra in paragrafo.split(" "):
            junto = f"{atual} {palavra}" if atual else palavra
            if atual and larg > 60 and alt > 2 * t and fonte(round(t * 1.25), negrito).getlength(junto) * folga > larg:
                linhas.append(atual)
                atual = palavra
            else:
                atual = junto
        linhas.append(atual)
    return linhas


FOLGA = 1.06  # a letra do jogo não é a Arial da medida: margem de 6%


def _ocupado(tag, a, r, tx, s, folga=FOLGA):
    """(esquerda, topo, direita, base) do que o texto s ocupa no controle."""
    x, y, larg, alt = r
    t, negrito = max(8, min(30, _num(tx, "FontSize", 11))), tx.get("Bold") == "true"
    linhas = quebrar(TD.limpar(s), larg, alt, t, negrito, folga)
    w, h = max(largura_do_texto(q, t, negrito) for q in linhas) * folga, len(linhas) * (t + 4)
    centro = a.get("Align") == "1" or "BUTTON" in tag
    x0 = x + (larg - w) / 2 if centro else x + larg - w if a.get("Align") == "2" else x
    y0 = y + max(0, (alt - h) / 2) if len(linhas) == 1 or centro else y
    return x0, y0, x0 + w, y0 + h


def _invade(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) if min(a[3], b[3]) - max(a[1], b[1]) > 4 else 0


def medir_encaixe(janela_lida, textos, folga=FOLGA, folga_botao=1.0):
    """{controle: [motivos]} dos textos que saem da janela ou do botão, passam da altura ou encostam num vizinho.
    textos: {controle: (texto na janela, texto de comparação)}. Com comparação, só conta o que piorou em relação a ela."""
    (tam, controles), achados = janela_lida, {}
    for tag, a, r, tx, _im in controles:
        texto, base = textos.get(a.get("Name"), ("", None))
        if tag == "Resource" or not TD.limpar(texto) or tx.get("String") != texto:
            continue
        novo = _ocupado(tag, a, r, tx, texto, folga)
        antes = _ocupado(tag, a, r, tx, base, folga) if base else (tam[0] / 2, 0, tam[0] / 2, 0)
        motivos = []
        if "BUTTON" in tag and r[2]:
            largura = largura_do_texto(texto, max(8, min(30, _num(tx, "FontSize", 11))), tx.get("Bold") == "true") * folga_botao
            if largura > r[2]:
                motivos.append(f"mais largo que o botão de {r[2]}")
        if tam[0] and (novo[2] > max(tam[0] - 6, antes[2]) or novo[0] < min(6, antes[0])):
            motivos.append("sai da janela")
        if r[3] and novo[3] - novo[1] > max(r[3], antes[3] - antes[1]) + 4:
            motivos.append(f"não cabe na altura de {r[3]}")
        for tag2, a2, r2, tx2, im2 in controles:
            if a2 is a or tag2 == "Resource" or r2 == r:  # no mesmo lugar: o jogo mostra um ou outro
                continue
            if TD.limpar(tx2.get("String", "")):
                outro = _ocupado(tag2, a2, r2, tx2, tx2["String"], folga)
            elif 0 < r2[2] <= 130 and 0 < r2[3] <= 60 and (im2 or tag2 not in ("LABEL", "STILLIMAGE")):
                outro = (r2[0], r2[1], r2[0] + r2[2], r2[1] + r2[3])
            else:
                continue
            if _invade(novo, outro) > max(2, _invade(antes, outro) + 1):
                quem = TD.limpar(tx2.get("String", "")).split("\n")[0][:30]
                motivos.append(f"encosta em {a2.get('Name')}" + (f" “{quem}”" if quem else "") + f" ({_invade(novo, outro):.0f} px)")
        if motivos:
            achados[a.get("Name")] = motivos
    return achados


def conferir_encaixe(pacote, registro):
    """O que uma tradução do registro piora em relação ao texto do servidor (ou o oficial escolhido, em relação ao nosso): sair
    da janela ou do botão, não caber na altura ou encostar num vizinho. Lista de frases; vazia = nada."""
    problemas, por_janela = [], {}
    for i in registro["textos"]:
        if i["tipo"] == "texto" and (i.get("decisao") == "servidor" or i["origem"] == "registro" and not i.get("decisao")):
            por_janela.setdefault(i["janela"], {})[i["controle"]] = \
                (TD.esperado(i), (i["tema"] if i.get("decisao") else i["servidor"]) or TD.esperado(i))
    for j, textos in sorted(por_janela.items()):
        aberta = TD.abrir(pacote, j)
        if aberta is not None:
            for c, motivos in medir_encaixe(ler_janela(aberta[0]), textos).items():
                problemas.append(f"{j} · {c} {TD.limpar(textos[c][0])!r}: {'; '.join(motivos)}")
    return problemas


def marcar_riscos(linhas, pacote, antes=None, arte=None, arte_antes=None):
    """Põe em cada linha 'risco' (alto, atenção ou nenhum) e 'motivo': quais textos podem quebrar o layout no jogo.
    alto = já não cabe na medida; atenção = só cabe se a letra do jogo não for mais larga que 15% acima da medida.
    Com o pacote de antes, diz também se o texto anterior já tinha o problema."""
    por_janela = {}
    for x in linhas:
        x["risco"], x["motivo"] = "", ""
        if x["tipo"] == "texto":
            por_janela.setdefault(x["janela"], []).append(x)
        elif x["tipo"] == "dica" and max(map(len, TD.limpar(x["tema"]).split("\n"))) > 90:
            x["risco"], x["motivo"] = "atenção", "dica com linha muito comprida"
        elif x["tipo"] == "imagem" and arte is not None and arte_antes is not None:
            from imagem import abrir_imagem
            a, b = (abrir_imagem(p.read_name(x["janela"])).size if p.find(x["janela"]) is not None else None for p in (arte_antes, arte))
            if a and b and a != b:
                x["risco"], x["motivo"] = "atenção", f"a imagem mudou de tamanho: {a[0]}x{a[1]} para {b[0]}x{b[1]}"
    for j, xs in por_janela.items():
        aberta = TD.abrir(pacote, j)
        if aberta is None:
            continue
        try:
            lida = ler_janela(aberta[0])
        except ValueError:  # XML malformado do servidor, que o jogo aceita
            for x in xs:
                x["risco"], x["motivo"] = "atenção", "janela não medida (arquivo malformado)"
            continue
        atuais = {c: (aberta[0][i:f], None) for (c, t), (i, f) in aberta[3].items() if t == "texto"}
        alto, justo = medir_encaixe(lida, atuais, 1.0), medir_encaixe(lida, atuais, 1.15, 1.15)
        velha, ja = TD.abrir(antes, j) if antes is not None else None, {}
        if velha:
            try:
                ja = medir_encaixe(ler_janela(velha[0]), {c: (velha[0][i:f], None) for (c, t), (i, f) in velha[3].items()
                                                         if t == "texto"}, 1.0)
            except ValueError:
                pass
        for x in xs:
            c = x["controle"]
            if c in alto or c in justo:
                x["risco"] = "alto" if c in alto else "atenção"
                x["motivo"] = ("" if c in alto else "com letra 15% maior, ") + "; ".join(alto.get(c) or justo[c]) + (" (já era assim antes)" if c in alto and c in ja else "")


class Desenhador:
    def __init__(self, arte):
        self.arte = arte
        self.imagem = lru_cache(maxsize=300)(self._imagem)
        self.resumo = lru_cache(maxsize=None)(self._resumo)

    def _bytes(self, arquivo):
        k = nome_da_arte(arquivo)
        return self.arte.read_name(k) if self.arte.find(k) is not None else b""

    def _resumo(self, arquivo):
        return hashlib.sha256(self._bytes(arquivo)).digest()

    def _imagem(self, arquivo):
        try:
            return Image.open(io.BytesIO(self._bytes(arquivo))).convert("RGBA")
        except (OSError, ValueError, NotImplementedError):
            return None

    def chave(self, xml):
        h = hashlib.sha256((VERSAO_DESENHO + xml).encode("utf-8"))
        for f in sorted(set(FIGURA.findall(xml))):
            h.update(self.resumo(f))
        return h.hexdigest()[:16]

    def desenhar(self, xml):
        tam, itens = ler_janela(xml)
        w = tam[0] or max([x[2][0] + x[2][2] for x in itens] + [180])
        h = tam[1] or max([x[2][1] + x[2][3] for x in itens] + [60])
        w, h = max(40, min(w, MAIOR[0])), max(24, min(h, MAIOR[1]))
        tela = Image.new("RGBA", (w, h), "#292b32")
        d = ImageDraw.Draw(tela)
        for tag, a, (x, y, larg, alt), tx, arquivo in itens:
            im = self.imagem(arquivo) if arquivo else None
            if im:
                iw, ih = larg or im.width, alt or im.height
                if 0 < iw <= 2500 and 0 < ih <= 2000 and x < w and y < h and x + iw > 0 and y + ih > 0:
                    parte = im.resize((iw, ih), Image.BILINEAR).crop((max(0, -x), max(0, -y), iw, ih))
                    tela.alpha_composite(parte, (max(0, x), max(0, y)))
            elif tag in ("CHECK", "RADIO", "EDIT", "LIST", "STILLIMAGEBUTTON") and larg > 0 and alt > 0:
                d.rectangle((x, y, x + larg - 1, y + alt - 1), outline="#626570")
            self._escrever(d, tag, a, (x, y, larg, alt), tx)
        return tela.convert("RGB")

    @staticmethod
    def _escrever(d, tag, a, caixa, tx):
        s = TD.limpar(tx.get("String", ""))
        if not s:
            return
        x, y, larg, alt = caixa
        t = max(8, min(30, _num(tx, "FontSize", 11)))
        ft = fonte(round(t * 1.25), tx.get("Bold") == "true")
        cor = tx.get("Color")
        if cor is None and tx.get("TextUpperColor", "0,0,0,0") != "0,0,0,0":
            cor = tx["TextUpperColor"]
        cor = tuple(int(v) for v in (cor or "245,237,226").split(",")[:3])
        linhas = quebrar(s[:400], larg, alt, t, tx.get("Bold") == "true")
        centro, direita = a.get("Align") == "1" or "BUTTON" in tag, a.get("Align") == "2"
        yy = y + max(0, (alt - len(linhas) * (t + 4)) // 2) if len(linhas) == 1 or centro else y
        for linha in linhas:
            d.text((x + larg // 2 if centro else x + larg if direita else x, yy), linha, font=ft, fill=cor,
                   anchor="mt" if centro else "rt" if direita else "lt", stroke_width=1, stroke_fill="#090909")
            yy += t + 4


def com_os_textos_do_servidor(texto, onde, linhas):
    trocas = [(*onde[x["controle"], x["tipo"]], x["novo"] if x["novo"] is not None else "") for x in linhas
              if (x["controle"], x["tipo"]) in onde]
    for ini, fim, valor in sorted(trocas, reverse=True):
        texto = texto[:ini] + valor + texto[fim:]
    return texto


def _miniatura(pacote, arquivo, pasta, usadas):
    """Imagem do surfaces.pck para o inventário, sobre fundo cinza; None se não existe ou não é imagem."""
    if pacote is None or pacote.find(arquivo) is None or arquivo.endswith(".txt"):
        return None
    dados = pacote.read_name(arquivo)
    nome = f"arte-{hashlib.sha256(dados + VERSAO_DESENHO.encode()).hexdigest()[:20]}.webp"
    p = os.path.join(pasta, nome)
    if not os.path.isfile(p):
        from imagem import abrir_imagem
        im = abrir_imagem(dados).convert("RGBA")
        im.thumbnail((480, 480))
        fundo = Image.new("RGBA", im.size, (72, 72, 80, 255))
        fundo.alpha_composite(im)
        fundo.convert("RGB").save(p + ".tmp", "WEBP", quality=88)
        os.replace(p + ".tmp", p)
    usadas.add(nome)
    with Image.open(p) as im:
        return [nome, *im.size]


def gravar_pagina(r, registro, pacote, arte, destino, versao, decisao=False, surf_servidor=None,
                  antes=None, desde=""):
    """Página com todas as janelas de r["linhas"]. As imagens têm o resumo do conteúdo no nome: só o que mudou é
    redesenhado, e as que ninguém usa mais são apagadas."""
    pasta = os.path.join(destino, "imagens")
    os.makedirs(pasta, exist_ok=True)
    des, grupos, usadas, dados = Desenhador(arte), {}, set(), []
    for x in r["linhas"]:
        grupos.setdefault(x.get("grupo") or x["janela"], []).append(x)
    for j, linhas in sorted(grupos.items(), key=lambda g: (registro["nomes"].get(g[0], "~" + g[0]).lower())):
        aberta, imagens, aviso = None if linhas[0].get("grupo") else TD.abrir(pacote, j), [], ""
        if linhas[0].get("grupo"):
            aviso = "Textos dentro de arquivos de imagem. O que está escrito em cada um foi lido à mão."
        elif aberta and not j.endswith(".stf"):
            try:
                velha = TD.abrir(antes, j) if antes is not None else None  # no relatório, a janela como saiu na outra versão
                for xml in (velha[0] if velha else com_os_textos_do_servidor(aberta[0], aberta[3], linhas), aberta[0]):
                    nome = f"{re.sub(r'[^0-9a-z_]+', '-', j.lower())}-{des.chave(xml)}.webp"
                    p = os.path.join(pasta, nome)
                    if not os.path.isfile(p):
                        des.desenhar(xml).save(p + ".tmp", "WEBP", quality=82)
                        os.replace(p + ".tmp", p)
                    with Image.open(p) as im:
                        imagens.append([nome, *im.size])
                    usadas.add(nome)
            except ValueError as ex:
                aviso = f"Janela não lida para a prévia ({ex}). Os textos abaixo estão completos."
        dados.append({"n": j, "nome": registro["nomes"].get(j, j), "ims": imagens, "aviso": aviso, "textos": [
            {"c": x["janela"] if x.get("grupo") else x["controle"], "j": x["janela"], "k": x["controle"], "esp": x["especie"], "risco": x.get("risco", ""), "motivo": x.get("motivo", ""), "of": x["oficial"],
             "fig": [_miniatura(p, x["janela"], pasta, usadas) for p in (surf_servidor, arte)] if x.get("grupo") else None,
             "tipo": x["tipo"], "antes": TD.limpar(x["servidor"]), "agora": TD.limpar(x["novo"]),
             "depois": TD.limpar(x["tema"]), "bruto": html.unescape(x["tema"] or ""), "sit": TD.SITUACOES[x["situacao"]],
             "aberta": x["situacao"] in TD.ABERTAS, "sumiu": x["situacao"] == "sumiu", "obs": x["observacao"],
             "hist": [f"{h['data']}: servidor “{TD.limpar(h['servidor'])}”, tema “{TD.limpar(h['tema'])}”" for h in x["historico"]]}
            for x in linhas]})
    for n in os.listdir(pasta):
        if n not in usadas:
            os.remove(os.path.join(pasta, n))
    with open(MODELO, encoding="utf-8") as f:
        modelo = f.read()
    info = {"versao": versao, "data": f"{datetime.datetime.now():%d/%m/%Y %H:%M}", "decisao": decisao, "desde": desde, "outros": r.get("outros", []),
            "faltam": [[f["janela"], registro["nomes"].get(f["janela"], ""), f["textos"]] for f in r.get("faltam", [])],
            "novos": [f"{x['janela']} · {x['controle']}: {TD.limpar(x['novo'])}" for x in r["novos"]]}
    j = lambda x: json.dumps(x, ensure_ascii=False).replace("<", "\\u003c")  # noqa: E731
    with open(os.path.join(destino, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(modelo.replace("__INFO__", j(info)).replace("__DADOS__", j(dados)))
    return os.path.join(destino, "index.html")
