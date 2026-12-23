"""Linha entre os blocos do minimapa: ajuste do radar à escala da interface do jogador.

Como o cliente faz (lido no ElementClient.exe, 24/11/2026; reproduz os três tamanhos da prova):
- escala da interface, com a caixa "Tamanho" ligada: min(largura/1024, altura/768), entre 0,78 e 1,5;
- tamanho do radar na tela: int((x + w) * escala) - int(x * escala);
- mapa desenhado: 2 * (int(radar * zoom) // 2) / zoom, com zoom 0,5 (mais perto), 1 e 2.
Se o radar na tela não for múltiplo de 4, sobram de 1 a 3 pixels sem mapa entre os blocos, nos zooms 0,5 e 1. A correção
muda o radar em até poucos pixels, mantendo o centro, para o tamanho na tela ser múltiplo de 4.
As faixas largas do zoom 2 são outro caso (o cliente só carrega 2 x 2 blocos) e não têm correção por arquivo.
"""
import re
import struct

RADAR = "Hide_2"
MAX_MUDANCA = 4


def _f32(v):
    return struct.unpack("<f", struct.pack("<f", v))[0]


def escala(largura, altura):
    return max(_f32(0.78), min(1.5, _f32(min(_f32(largura / 1024), _f32(altura / 768)))))


def na_tela(pos, tam, esc):
    return int(_f32((pos + tam) * esc)) - int(_f32(pos * esc))


def fendas(px):
    """Pixels sem mapa nos zooms 0,5 e 1."""
    return tuple(px - (int(px * z) // 2 * 2) / z for z in (0.5, 1))


def ajustar_eixo(pos, tam, esc):
    """(pos, tam) mais próximos do original em que o radar na tela é múltiplo de 4; o centro anda no máximo 0,5."""
    if na_tela(pos, tam, esc) % 4 == 0:
        return pos, tam
    melhor = None
    for dt in range(-MAX_MUDANCA, MAX_MUDANCA + 1):
        for dp in range(-MAX_MUDANCA, MAX_MUDANCA + 1):
            centro = abs(dp + dt / 2)
            if centro <= 0.5 and na_tela(pos + dp, tam + dt, esc) % 4 == 0:
                nota = (abs(dt), centro, dt > 0)
                if melhor is None or nota < melhor[0]:
                    melhor = (nota, (pos + dp, tam + dt))
    return melhor[1] if melhor else (pos, tam)


def _decodificar(dados):
    if dados.startswith(b"\xff\xfe"):
        return b"\xff\xfe", "utf-16-le", dados[2:].decode("utf-16-le")
    if dados.startswith(b"\xef\xbb\xbf"):
        return b"\xef\xbb\xbf", "utf-8", dados[3:].decode("utf-8")
    raise ValueError("map.xml com codificação desconhecida")


def ajustar_mapa(dados, largura, altura):
    """map.xml com o radar ajustado à tela. Devolve os mesmos bytes quando não há o que mudar."""
    esc = escala(largura, altura)
    bom, enc, txt = _decodificar(dados)
    tags = list(re.finditer(r'<IMAGEPICTURE\s+Name="' + RADAR + r'"[^>]*>', txt))
    if len(tags) != 1:
        raise ValueError(f"o controle {RADAR} {'não existe' if not tags else 'aparece mais de uma vez'} no map.xml")
    tag = tags[0].group(0)
    v = {a: int(re.search(r'\s' + a + r'="(-?\d+)"', tag).group(1)) for a in ("x", "y", "Width", "Height")}
    v["x"], v["Width"] = ajustar_eixo(v["x"], v["Width"], esc)
    v["y"], v["Height"] = ajustar_eixo(v["y"], v["Height"], esc)
    nova = tag
    for a, n in v.items():
        nova = re.sub(r'(\s' + a + r'=")-?\d+(")', lambda m, n=n: f"{m.group(1)}{n}{m.group(2)}", nova, count=1)
    if nova == tag:
        return dados
    return bom + (txt[:tags[0].start()] + nova + txt[tags[0].end():]).encode(enc)


def video(dados_ini):
    """{largura, altura, escala} do SystemSettings.ini; None se não der para saber."""
    txt = dados_ini.decode("latin-1").replace("\0", "")
    v = {}
    for k in ("RenderWid", "RenderHei", "ScaleUI"):
        m = re.search(r"(?im)^\s*" + k + r"\s*=\s*(\d+)", txt)
        v[k] = int(m.group(1)) if m else 0
    if not (200 <= v["RenderWid"] <= 20000 and 200 <= v["RenderHei"] <= 20000):
        return None
    return {"largura": v["RenderWid"], "altura": v["RenderHei"],
            "escala": escala(v["RenderWid"], v["RenderHei"]) if v["ScaleUI"] else 1.0, "escala_ligada": bool(v["ScaleUI"])}


def tela_do_jogo(dados_ini):
    """'LARGURAxALTURA' se a escala da interface estiver ligada; '' se desligada ou desconhecida."""
    v = video(dados_ini)
    return f"{v['largura']}x{v['altura']}" if v and v["escala_ligada"] else ""
