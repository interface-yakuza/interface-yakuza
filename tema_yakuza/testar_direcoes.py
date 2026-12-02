"""Testes das letras de direção do minimapa.

    python testar_direcoes.py

Lê o surfaces.pck base só para leitura. Nenhum pacote é gravado.
"""
import copy
import sys
import os

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import tema_yakuza as TY  # noqa: E402
from pck import Pck  # noqa: E402

CFG = TY.TEMA["direcoes_minimapa"]
falhas = []


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def aborta(cfg, variante, trecho):
    try:
        TY.desenhar_direcoes(cfg, variante)
        return False
    except TY.ErroDirecoes as ex:
        return trecho in str(ex)


def main():
    print("1) Variantes A e B")
    for v in ("A", "B"):
        var = CFG["variantes"][v]
        a, b = TY.desenhar_direcoes(CFG, v), TY.desenhar_direcoes(CFG, v)
        conferir(a.tobytes() == b.tobytes(), f"{v}: duas gerações iguais byte a byte")
        conferir(a.size == (var["largura"], var["altura"]) and a.mode == "RGBA", f"{v}: {a.size}, RGBA")
        alfa = a.getchannel("A")
        caixa = alfa.getbbox()
        conferir(caixa is not None and caixa[0] >= 0 and caixa[1] >= 0, f"{v}: letras dentro da textura {caixa}")
        w, h = a.size
        cantos = [alfa.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, h // 2))]
        conferir(not any(cantos), f"{v}: fundo transparente (cantos e centro)")
        # uma letra em cada quadrante (N em cima, S embaixo, O à esquerda, L à direita)
        m = 6
        faixas = {"N": (w // 2 - m, 0, w // 2 + m, h // 4), "S": (w // 2 - m, 3 * h // 4, w // 2 + m, h),
                  "O": (0, h // 2 - m, w // 4, h // 2 + m), "L": (3 * w // 4, h // 2 - m, w, h // 2 + m)}
        conferir(all(alfa.crop(r).getbbox() for r in faixas.values()), f"{v}: uma letra em cada direção")
        cores = {px[:3] for px in a.getdata() if px[3] == 255}
        conferir(tuple(CFG["cor"]) in cores and tuple(CFG["contorno"]) in cores, f"{v}: vermelho e contorno escuro")

    print("2) Arquivo no formato do original")
    with Pck(TY.caminho("base_pck")) as base:
        orig = base.read_name(CFG["arquivo"].lower())
        caminho_arq, dados, im = TY.montar_direcoes(base)
    conferir(caminho_arq == CFG["arquivo"].lower(), caminho_arq)
    conferir(TY.info_tga(dados)[:2] == TY.info_tga(orig)[:2] == (2, 32), "TGA sem RLE, 32 bits, como o original")
    conferir(TY.info_tga(dados)[2] == TY.info_tga(orig)[2], "mesma origem (topo/base) do original")
    relida = TY.abrir_imagem(dados).convert("RGBA")
    conferir(relida.tobytes() == im.tobytes(), "relida pelo Pillow igual à desenhada")
    ativa = CFG["variantes"][CFG["variante_ativa"]]
    conferir(im.size == (ativa["largura"], ativa["altura"]), f"tamanho da variante ativa ({CFG['variante_ativa']})")

    print("3) Configuração inválida aborta")
    casos = []
    c = copy.deepcopy(CFG); c["variantes"]["A"]["raio"] = 60
    casos.append((c, "A", "não cabe"))
    c = copy.deepcopy(CFG); c["variantes"]["B"]["fonte_px"] = 0
    casos.append((c, "B", "fonte_px"))
    c = copy.deepcopy(CFG); c["cor"] = [300, 0, 0]
    casos.append((c, "B", "cor"))
    c = copy.deepcopy(CFG); c["contorno"] = "preto"
    casos.append((c, "B", "contorno"))
    c = copy.deepcopy(CFG); del c["letras"]["L"]
    casos.append((c, "B", "letras"))
    c = copy.deepcopy(CFG); c["fontes"] = ["nao_existe_123.ttf"]
    casos.append((c, "B", "fontes"))
    casos.append((CFG, "Z", "não existe"))
    for cfg, v, trecho in casos:
        conferir(aborta(cfg, v, trecho), f"variante {v}: aborta ({trecho})")

    print()
    if falhas:
        print(f"{len(falhas)} falha(s).")
        sys.exit(1)
    print("Todos os testes passaram.")


if __name__ == "__main__":
    main()
