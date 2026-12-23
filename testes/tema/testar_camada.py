"""Camada 0 das janelas: o interfaces.pck montado é o do servidor.

    python testar_camada.py

Lê a origem (tema.json -> caminhos.elements_oficial) e, se existir, o saida\\tema\\interfaces.pck. Nada é gravado.
"""
import os
import sys
from io import BytesIO

from PIL import Image

sys.dont_write_bytecode = True
import tema_yakuza as TY  # noqa: E402
from pck import Pck  # noqa: E402

falhas = []


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def entradas(p):
    return {p.name(e): p.read(e) for e in p.entries}


def main():
    buf = BytesIO()
    amostra = Image.new("RGBA", (2, 2))
    amostra.putdata([(11, 22, 33, 44), (255, 0, 1, 0), (0, 4, 255, 255), (89, 123, 45, 128)])
    amostra.save(buf, "DDS")
    atlas = TY.SV.Atlas(b"1\n1\n2\n2\na\nb\nc\nd", buf.getvalue())
    conferir(atlas.imagem().tobytes() == amostra.tobytes(), "atlas BGRA preserva cores, ordem e transparência")
    origem = TY.caminho("elements_oficial")
    with Pck(os.path.join(origem, "interfaces.pck")) as s:
        servidor = entradas(s)
    m = TY.Montagem(origem, camada=0)
    try:
        m.sobras()
        conferir({k: m.inter.read(k) for k in m.inter.entries} == servidor,
                 "camada 0: as mesmas entradas do servidor, sem sobras removidas, e o mesmo conteúdo")
    finally:
        m.fechar()
    montado = os.path.join(TY.SAIDA, "interfaces.pck")
    if os.path.isfile(montado) and TY.TEMA.get("camada_janelas") == 0:
        with Pck(montado) as p:
            conferir(entradas(p) == servidor, "saida\\tema\\interfaces.pck é o do servidor")
    try:
        TY.Montagem(origem, camada=9)
        conferir(False, "camada que não existe para a montagem")
    except SystemExit as ex:
        conferir("Camada 9" in str(ex), "camada que não existe para a montagem")
    if falhas:
        print(f"{len(falhas)} falha(s).")
        sys.exit(1)
    print("Todos os testes passaram.")


if __name__ == "__main__":
    main()
