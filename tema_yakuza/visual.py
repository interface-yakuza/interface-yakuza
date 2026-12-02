"""Texturas dos estilos visuais do instalador (tarefa 1.4).

    python visual.py            ->  saida\\visual\\<painel>\\<estilo>.<ext> + saida\\visual\\visual.json

Painéis: equipe_fundo, inventario, personagem, habilidades, cla (estilos tinta e sombra), grupo_mascote (katanas, dragao e
nenhuma), quadro_alvo (a faixa embaixo do HP e MP: yakuza e serpente) e icone_chi (chama e sakura; cada estilo grava o
chi aceso e o apagado). O estilo padrão de cada um ('original' nos painéis, 'torii' no grupo) é o do tema e não gera nada: o instalador
só grava o que difere do padrão. As artes vêm de slots_visual.json -> aprovadas (versão gerada + SHA-256 conferido) e
passam pelo mesmo ajuste do empacotamento (tema_yakuza.montar_alvos), sobre a base do tema. 'nenhuma' é a textura Yakuza
do grupo com o alfa zerado (a moldura da janela de grupo fica sem a imagem). Só lê pacotes; grava só em saida\\visual.

Ajustes por estilo em 'aprovadas' (feitos por código sobre a arte aprovada, sem gerar de novo):
  "clarear": [gama, ganho]   curva que sobe os meios-tons; o preto continua preto (Sombra mais clara, 26/11/2026)
  "niveis": [preto, branco, gama]  estica o intervalo preto..branco para 0..255 e aplica a gama (contraste da Sombra)
  "base_na_viga": true       grupo: corta o que pende abaixo da viga (a cauda do dragão) e desce a arte, para a viga
                             ficar junto do primeiro jogador como nas outras imagens (pedido do teste no jogo)
  "afastar": [zoom, cx, cy]  a arte fica menor numa tela preta zoom vezes maior, com o centro em cx, cy (frações; cy
                             é opcional e vale 0,5)
  "previa_brilho": fator     só a miniatura do Configurador (vai ao visual.json): a textura não muda. Para a prévia
                             parecer com o jogo quando a janela escurece a arte (Sombra do clã, 27/11/2026)
"""
import hashlib
import shutil
import json
import os
import sys

sys.dont_write_bytecode = True
from PIL import Image  # noqa: E402

import tema_yakuza as T  # noqa: E402
from pck import Pck  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # yakuza-pw (projeto.py)
import projeto as PJ  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
DESTINO = os.path.join(PJ.SAIDA_TEMA, "visual")
PADRAO = {"equipe_fundo": "original", "inventario": "original", "personagem": "original", "habilidades": "original",
          "cla": "original", "grupo_mascote": "torii", "quadro_alvo": "original", "icone_chi": "original"}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def config():
    return T.carregar_json("slots_visual.json")


OPCOES = os.path.join(AQUI, "arte", "opcoes")  # artes aprovadas das opções (no repositório)


def arte_aprovada(info):
    """Arte aprovada da opção, de arte\\opcoes; se ela acabou de ser aprovada e só existe nas variantes geradas,
    é copiada para arte\\opcoes depois de conferido o SHA-256."""
    nome = f"{info['slot']}_v{info['versao']}"
    p = os.path.join(OPCOES, nome + ".png")
    if not os.path.isfile(p):
        g = os.path.join(T.GERADA, nome + ".png")
        if not os.path.isfile(g):
            raise SystemExit(f"Falta a arte aprovada {nome}.png em {OPCOES}. Nada foi gerado.")
        with open(g, "rb") as f:
            if sha(f.read()) != info["sha256"]:
                raise SystemExit(f"{g} mudou depois da aprovação (SHA-256 diferente). Nada foi gerado.")
        os.makedirs(OPCOES, exist_ok=True)
        for ext in (".png", ".json"):
            if os.path.isfile(os.path.join(T.GERADA, nome + ext)):
                shutil.copy2(os.path.join(T.GERADA, nome + ext), os.path.join(OPCOES, nome + ext))
    with open(p, "rb") as f:
        dados = f.read()
    if sha(dados) != info["sha256"]:
        raise SystemExit(f"{p} mudou depois da aprovação (SHA-256 diferente). Nada foi gerado.")
    im = Image.open(p)
    im.load()
    return ajustar_arte(im, info)


def base_na_viga(dados, alvo, orig):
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


def textura_tema(caminho):
    """Arquivo do estilo padrão como o tema o publica (a versão mais nova de distribuicao)."""
    pacote = caminho.split("\\", 1)[0] + ".pck"
    with Pck(os.path.join(T.caminho("distribuicao"), versao_atual(), pacote)) as p:
        return p.read_name(caminho)


# Grupo sem imagem: a janela encolhe até a linha do título, para os botões ficarem logo acima dos personagens
# (o primeiro jogador aparece embaixo da janela; pedido do teste no jogo, 26/11/2026).
GRUPO_XML = "interfaces\\teammain.xml"
GRUPO_SEM_IMAGEM = {"Win_TeamMain": {"Height": 28}, "Edit_01": {"Height": 27}, "Control_187688941": {"y": 4},
                    "Chk_Mini": {"y": 6}, "Btn_Arrow": {"y": 6}, "Chk_Buff": {"y": 6}}


# Título e botões logo acima de onde a imagem começa (o tema faz o mesmo para o Torii em tema.json -> layout_texto):
# título em topo - 22, botões em topo - 19 (18 px de altura, terminam 1 px acima da arte).
GRUPO_TITULO, GRUPO_BOTOES = ("Control_187688941",), ("Chk_Mini", "Btn_Arrow", "Chk_Buff")


def ajustes_grupo_topo(topo):
    a = {c: {"y": max(0, topo - 22)} for c in GRUPO_TITULO}
    a.update({c: {"y": max(0, topo - 19)} for c in GRUPO_BOTOES})
    return a


def topo_da_arte(dados):
    im = T.abrir_imagem(dados).convert("RGBA")
    return im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()[1]


def xml_grupo_sem_imagem():
    return xml_grupo(GRUPO_SEM_IMAGEM)


def xml_grupo(ajustes):
    dados = textura_tema(GRUPO_XML)
    texto, enc, bom = T.decodificar_xml(dados)
    for ctl, attrs in ajustes.items():
        texto, n = T.ajustar_controle(texto, ctl, attrs)
        if n != 1:
            raise SystemExit(f"{GRUPO_XML}: o controle {ctl} aparece {n} vezes; nada foi gerado.")
    novo = bom + texto.encode(enc)
    if T.decodificar_xml(novo) != (texto, enc, bom):
        raise SystemExit(f"{GRUPO_XML}: o XML ajustado não relê igual; nada foi gerado.")
    return novo


def versao_atual():
    vs = [v for v in os.listdir(T.caminho("distribuicao")) if v.startswith("v") and os.path.isfile(
        os.path.join(T.caminho("distribuicao"), v, "surfaces.pck"))]
    return max(vs, key=lambda v: tuple(int(x) for x in v[1:].split("-")[0].split(".")))


def gerar(destino=DESTINO):
    cfg = config()
    aprovadas = cfg["aprovadas"]
    manifesto = {"versao_tema": versao_atual(), "padrao": PADRAO, "nomes": cfg["nomes"], "paineis": {}}
    with Pck(T.caminho("base_pck")) as base:
        for painel, estilos in aprovadas.items():
            # os arquivos de cada estilo: os alvos do slot das opções (o chi tem o aceso e o apagado; a faixa do HP/MP
            # só o tg_2, porque o tg.tga do slot do tema não é usado por nenhum XML)
            alvos = T.SLOT[next(iter(estilos.values()))["slot"]]["alvos"]
            item = {"caminhos": [a["caminho"] for a in alvos], "estilos": {}}
            if painel == "grupo_mascote":
                item["caminhos"].append(GRUPO_XML)
            todos = dict(estilos)
            if painel == "grupo_mascote":
                todos["nenhuma"] = None
            for estilo, info in todos.items():
                if info is None:  # 'nenhuma': a textura do tema com o alfa zerado, no mesmo formato
                    orig = textura_tema(alvos[0]["caminho"])
                    im = T.abrir_imagem(orig).convert("RGBA")
                    im.putalpha(0)
                    dados_alvos = {alvos[0]["caminho"].lower(): T.gravar(im, alvos[0], orig),
                                   GRUPO_XML.lower(): xml_grupo_sem_imagem()}
                else:
                    slot = T.SLOT[info["slot"]]
                    if [a["caminho"] for a in slot["alvos"]] != item["caminhos"][:len(slot["alvos"])]:
                        raise SystemExit(f"{painel}: o slot {info['slot']} grava outros arquivos que os do painel.")
                    dados_alvos, _imgs = T.montar_alvos(slot, arte_aprovada(info), base)
                    if info.get("base_na_viga"):
                        c = alvos[0]["caminho"].lower()
                        dados_alvos[c] = base_na_viga(dados_alvos[c], alvos[0], base.read_name(alvos[0]["caminho"]))
                    if painel == "grupo_mascote":
                        topo = topo_da_arte(dados_alvos[alvos[0]["caminho"].lower()])
                        dados_alvos[GRUPO_XML.lower()] = xml_grupo(ajustes_grupo_topo(topo))
                arquivos = {}
                for i, caminho in enumerate(item["caminhos"][:len(dados_alvos)]):
                    dados = dados_alvos[caminho.lower()]
                    ext = caminho.rsplit(".", 1)[1].lower()
                    rel = os.path.join(painel, f"{estilo}.{ext}" if i == 0 else f"{estilo}_{i + 1}.{ext}")
                    os.makedirs(os.path.join(destino, painel), exist_ok=True)
                    with open(os.path.join(destino, rel), "wb") as f:
                        f.write(dados)
                    arquivos[caminho] = {"arquivo": rel.replace("\\", "/"), "tamanho": len(dados), "sha256": sha(dados)}
                item["estilos"][estilo] = {"arquivos": arquivos,
                                           "de": None if info is None else f"{info['slot']}_v{info['versao']}"}
                if info and "previa_brilho" in info:
                    item["estilos"][estilo]["previa_brilho"] = info["previa_brilho"]
            manifesto["paineis"][painel] = item
    with open(os.path.join(destino, "visual.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifesto, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return manifesto


if __name__ == "__main__":
    m = gerar()
    for painel, item in m["paineis"].items():
        print(f"{painel:14} {', '.join(item['caminhos'])}: " + ", ".join(
            f"{e} ({sum(a['tamanho'] for a in v['arquivos'].values())} B)" for e, v in item["estilos"].items()))
    print("Manifesto:", os.path.join(DESTINO, "visual.json"))
