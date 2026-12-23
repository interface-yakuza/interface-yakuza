"""Texturas dos estilos visuais do instalador (tarefa 1.4).

    python visual.py            ->  saida\\visual\\<painel>\\<estilo>.<ext> + saida\\visual\\visual.json

Painéis: equipe_fundo, inventario, personagem, habilidades, cla (estilos tinta e sombra), grupo_mascote (torii, katanas, dragao e
nenhuma), quadro_alvo (a faixa embaixo do HP e MP: yakuza e serpente) e icone_chi (chama e sakura; cada estilo grava o
chi aceso e o apagado). O instalador só grava o que difere do padrão, que já vem nos pacotes (camada_padrao.PADRAO);
o "original" dos painéis que têm outro padrão e o Torii do grupo saem das texturas guardadas em visual_base. As artes
vêm de slots_visual.json -> aprovadas (versão gerada + SHA-256 conferido) e passam pelo mesmo ajuste do empacotamento
(tema_yakuza.montar_alvos), sobre a base do tema. 'nenhuma' mantém só o cabeçalho de Grupo. Só lê pacotes; grava só em
saida\\visual.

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
import json
import os
import sys

sys.dont_write_bytecode = True
from PIL import Image  # noqa: E402

import tema_yakuza as T  # noqa: E402
import camada_padrao as CP  # noqa: E402
from pck import Pck  # noqa: E402
import projeto as PJ  # noqa: E402
import atualizacao as AT  # noqa: E402

DESTINO = os.path.join(PJ.SAIDA_TEMA, "visual")
PADRAO = CP.PADRAO


def sha(b):
    return hashlib.sha256(b).hexdigest()


def config():
    return T.carregar_json("slots_visual.json")


def versao_atual():
    """A versão mais nova em distribuicao, na mesma ordem que o programa usa (beta < beta2 < final)."""
    dist = T.caminho("distribuicao")
    vs = [v for v in os.listdir(dist) if AT.versao_partes(v) and os.path.isfile(os.path.join(dist, v, "surfaces.pck"))]
    return max(vs, key=AT.versao_partes)


def guardado(pasta, caminho):
    """Textura de antes da camada padrão, guardada com a versão publicada em pasta."""
    p = os.path.join(pasta, CP.guardada(caminho))
    if not os.path.isfile(p):
        raise SystemExit(f"Falta {p}: a versão não guarda a textura de antes da camada padrão. "
                         "Monte e publique de novo com o tema atual. Nada foi gerado.")
    with open(p, "rb") as f:
        return f.read()


def grupo_da_versao(pasta):
    """(arte do grupo anterior à camada padrão, teammain.xml) da versão publicada em pasta."""
    arte = os.path.join(pasta, CP.ARTE_GRUPO)
    if not os.path.isfile(arte):
        raise SystemExit(f"Falta {arte}: a versão não guarda a arte do grupo de antes da camada padrão. "
                         "Monte e publique de novo com o tema atual. Nada foi gerado.")
    with open(arte, "rb") as f, Pck(os.path.join(pasta, "interfaces.pck")) as p:
        return f.read(), p.read_name(CP.GRUPO_XML)


def gerar(destino=DESTINO, versao_dir=None):
    versao_dir = versao_dir or os.path.join(T.caminho("distribuicao"), versao_atual())
    frame, xml_grupo = grupo_da_versao(versao_dir)
    cfg = config()
    aprovadas = cfg["aprovadas"]
    manifesto = {"versao_tema": os.path.basename(versao_dir), "padrao": PADRAO, "nomes": cfg["nomes"], "paineis": {}}
    with Pck(T.caminho("base_pck")) as base:
        for painel, estilos in aprovadas.items():
            # os arquivos de cada estilo: os alvos do slot das opções (o chi tem o aceso e o apagado; a faixa do HP/MP
            # só o tg_2, porque o tg.tga do slot do tema não é usado por nenhum XML)
            alvos = T.SLOT[next(iter(estilos.values()))["slot"]]["alvos"]
            item = {"caminhos": [a["caminho"] for a in alvos], "estilos": {}}
            if painel == "grupo_mascote":
                item["caminhos"] = [CP.GRUPO_FRAME, CP.GRUPO_XML]
            todos = dict(estilos)
            if painel == "grupo_mascote":
                todos.update(torii=None, nenhuma=None)  # sem arte própria: saem da guardada
            elif PADRAO[painel] != "original":
                todos["original"] = None
            todos.pop(PADRAO[painel], None)  # o padrão já está nos pacotes
            for estilo, info in todos.items():
                if info is None and painel == "grupo_mascote":
                    dados_alvos = CP.grupo_montado(T, estilo, None, frame, xml_grupo)
                elif info is None:
                    dados_alvos = {c.lower(): guardado(versao_dir, c) for c in item["caminhos"]}
                else:
                    slot = T.SLOT[info["slot"]]
                    if [a["caminho"] for a in slot["alvos"]] != [a["caminho"] for a in alvos]:
                        raise SystemExit(f"{painel}: o slot {info['slot']} grava outros arquivos que os do painel.")
                    dados_alvos = CP.estilo_montado(T, info, base)
                    if painel == "grupo_mascote":
                        dados_alvos = CP.grupo_montado(T, estilo, dados_alvos[alvos[0]["caminho"].lower()], frame, xml_grupo)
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
