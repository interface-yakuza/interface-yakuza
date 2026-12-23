"""Camada padrão (camada_padrao.py): botões de entrada e visual padrão dentro dos pacotes montados.

    python testar_camada_padrao.py

Lê o saida\\tema já montado (rode o empacotar antes). Só grava numa pasta temporária.
"""
import io
import os
import sys
import tempfile
from xml.etree import ElementTree as ET

from PIL import Image

sys.dont_write_bytecode = True
import tema_yakuza as T  # noqa: E402
import camada_padrao as CP  # noqa: E402
import botoes_entrada as BE  # noqa: E402
import visual as V  # noqa: E402
from pck import Pck  # noqa: E402

falhas = []


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def testar_ordem():
    antes = T.TEMA["caminhos"]["distribuicao"]
    try:
        with tempfile.TemporaryDirectory() as raiz:
            T.TEMA["caminhos"]["distribuicao"] = raiz
            for v in ("v1.2.2", "v1.3.0-beta", "v1.3.0-beta2", "sobras"):
                os.makedirs(os.path.join(raiz, v))
                open(os.path.join(raiz, v, "surfaces.pck"), "wb").close()
            conferir(V.versao_atual() == "v1.3.0-beta2", "beta2 é mais nova que beta")
            try:
                V.grupo_da_versao(os.path.join(raiz, "v1.3.0-beta"))
                conferir(False, "versão sem a arte anterior à camada é recusada")
            except SystemExit as ex:
                conferir("arte do grupo" in str(ex), "versão sem a arte anterior à camada é recusada")
    finally:
        T.TEMA["caminhos"]["distribuicao"] = antes


def testar_montagem():
    pasta = T.SAIDA
    arte = os.path.join(pasta, CP.ARTE_GRUPO)
    conferir(os.path.isfile(arte), "a montagem guarda a arte do grupo de antes da camada")
    if not os.path.isfile(arte):
        return
    with open(arte, "rb") as f:
        frame = f.read()
    with Pck(os.path.join(pasta, "interfaces.pck")) as i, Pck(os.path.join(pasta, "surfaces.pck")) as s:
        texturas = set()
        for janela, nomes in BE.JANELAS.items():
            texto = T.decodificar_xml(i.read_name(f"interfaces\\{janela}.xml"))[0]
            raiz = ET.fromstring(texto.lstrip("\ufeff"))
            for nome in nomes:
                ctl = raiz.find(f"./STILLIMAGEBUTTON[@Name='{nome}']")
                for tag in BE.ESTADOS:
                    rel = ctl.find("Resource/" + tag).get("FileName")
                    dados = s.read_name("surfaces\\" + rel) if rel.startswith("0zig\\entrada\\") else None
                    certo = dados is not None and Image.open(io.BytesIO(dados)).size == (
                        int(ctl.get("Width")), int(ctl.get("Height")))
                    if certo:
                        texturas.add(rel)
                    else:
                        conferir(False, f"{janela}.{nome}.{tag}: botão novo com o tamanho do controle")
        conferir(len(texturas) == 18, f"login e seleção de personagem com os 18 botões novos ({len(texturas)})")
        aprovadas = T.carregar_json("slots_visual.json")["aprovadas"]
        with Pck(T.caminho("base_pck")) as base:
            for painel, estilo in CP.PADRAO.items():
                if estilo == "original" or painel == "grupo_mascote":
                    continue
                for caminho, dados in CP.estilo_montado(T, aprovadas[painel][estilo], base).items():
                    conferir(s.read_name(caminho) == dados, f"{painel}: os pacotes trazem o estilo {estilo}")
                    antes = os.path.join(pasta, CP.guardada(caminho))
                    conferir(os.path.isfile(antes) and open(antes, "rb").read() != dados,
                             f"{painel}: a textura de antes fica guardada para o Original")
            dragao = next(iter(CP.estilo_montado(T, aprovadas["grupo_mascote"][CP.GRUPO_PADRAO], base).values()))
        refeito = CP.grupo_montado(T, CP.GRUPO_PADRAO, dragao, frame, i.read_name(CP.GRUPO_XML))
        conferir(s.read_name(CP.GRUPO_FRAME) == refeito[CP.GRUPO_FRAME], "a arte do grupo nos pacotes é o padrão Dragão")
        conferir(i.read_name(CP.GRUPO_XML) == refeito[CP.GRUPO_XML], "a janela do grupo tem a altura do padrão")
        conferir(s.read_name(CP.GRUPO_FRAME) != frame, "a arte guardada é a de antes da camada")


def main():
    testar_ordem()
    testar_montagem()
    if falhas:
        print(f"{len(falhas)} falha(s).")
        sys.exit(1)
    print("Todos os testes passaram.")


if __name__ == "__main__":
    main()
