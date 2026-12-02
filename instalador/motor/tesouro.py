"""Caça ao Tesouro: extrai do surfaces.pck da pasta do jogo os tiles do mapa detalhado (surfaces\\maps\\RRC.dds) para
o cache do Configurador, que faz a busca do print da quest.

Só lê a pasta do jogo. O mapa é uma grade de 8 colunas × 11 linhas de tiles de 1024×1024 px (1 px = 1 m); o tile
RRC.dds fica na linha RR e na coluna C. Os tiles são gravados como estão no pacote (DDS), e tiles.json registra o
.pck de onde vieram (caminho, tamanho e data): enquanto eles não mudam, o cache é reaproveitado.
"""
import os
import re

from _base import ErroMotor
import camadas as C
import estado as E

RE_TILE = re.compile(r"surfaces\\maps\\(\d\d)(\d)\.dds$")
COLUNAS, LINHAS, LADO = 8, 11, 1024
INDICE = "tiles.json"


def _carimbo(p):
    st = os.stat(p)
    return {"caminho": os.path.abspath(p), "tamanho": st.st_size, "mtime_ns": st.st_mtime_ns}


def extrair_mapa(jogo, destino, progresso=None):
    """Grava destino\\RRC.dds e destino\\tiles.json. Devolve o índice (com 'reaproveitado')."""
    pck = os.path.join(jogo or "", "surfaces.pck")
    if not jogo or not os.path.isfile(pck):
        raise ErroMotor("sem_mapa", "Não achei o surfaces.pck na pasta do jogo escolhida.")
    carimbo = _carimbo(pck)
    idx_path = os.path.join(destino, INDICE)
    if os.path.isfile(idx_path):
        try:
            ant = E.ler_json(idx_path)
        except (OSError, ValueError):
            ant = None
        if ant and ant.get("pck") == carimbo and all(os.path.isfile(os.path.join(destino, t["arquivo"]))
                                                      for t in ant.get("tiles", [])):
            return dict(ant, reaproveitado=True)
    try:
        f = open(pck, "rb")  # o Python abre com compartilhamento de leitura: funciona com o jogo aberto
    except OSError as ex:
        raise ErroMotor("sem_mapa", f"Não consegui ler o surfaces.pck ({ex.strerror or ex}).")
    with f:
        try:
            t = C.Tabela(f)
        except C.PckError as ex:
            raise ErroMotor("sem_mapa", f"O surfaces.pck da pasta do jogo está ilegível ({ex}).")
        tiles = sorted((n, RE_TILE.search(n)) for n, _ in t.nomes_e_tamanhos() if RE_TILE.search(n))
        tiles = [(n, int(m.group(1)), int(m.group(2))) for n, m in tiles
                 if int(m.group(1)) < LINHAS and int(m.group(2)) < COLUNAS]
        if not tiles:
            raise ErroMotor("sem_mapa", "O surfaces.pck da pasta do jogo não tem os tiles do mapa detalhado.")
        os.makedirs(destino, exist_ok=True)
        if os.path.isfile(idx_path):
            os.remove(idx_path)  # o índice só volta quando todos os tiles estiverem gravados
        lista = []
        for i, (nome, linha, coluna) in enumerate(tiles, 1):
            dados = C.ler_entrada(f, t, nome)
            arq = f"{linha:02d}{coluna}.dds"
            E.gravar_arquivo(os.path.join(destino, arq), dados)
            lista.append({"arquivo": arq, "linha": linha, "coluna": coluna, "tamanho": len(dados)})
            if progresso:
                progresso(etapa="mapa", feito=i, total=len(tiles))
    if _carimbo(pck) != carimbo:
        raise ErroMotor("sem_mapa", "O surfaces.pck mudou durante a leitura. Tente de novo.")
    indice = {"pck": carimbo, "grade": {"colunas": COLUNAS, "linhas": LINHAS, "lado": LADO}, "tiles": lista}
    E.gravar_json(idx_path, indice)
    return dict(indice, reaproveitado=False)
