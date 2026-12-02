"""Testes do pacote de dados da base (base.py) com pacotes pequenos feitos aqui mesmo.

    python testar_base.py

Cobre: cada classe de entrada (igual ao servidor, guardada, molde, guardada a pedido), moldes neutros (dds, tga
cru e RLE, png, jpg, xml), divisão em partes, origens intocadas, recriação igual entrada por entrada, servidor
atualizado e entrada que sumiu (avisos), dados alterados (recusa) e reaproveitamento.
"""
import io
import os
import shutil
import struct
import sys
import tempfile
import zlib

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import base as BS  # noqa: E402
from pck import GUARD1, GUARD2, K1, Pck, _gravar  # noqa: E402

FALHAS = []


def ok(cond, msg):
    print(("ok    " if cond else "FALHA ") + msg)
    if not cond:
        FALHAS.append(msg)


def rodape():
    r = bytearray(280)
    struct.pack_into("<III", r, 0, GUARD1, 2, 0 ^ K1)
    struct.pack_into("<III", r, 280 - 12, GUARD2, 0, 2)
    return bytes(r)


CAB = b"\xef\x23\xca\x4d" + bytes(8)


def pck(path, itens):
    """itens: [(nome, bytes)] na ordem."""
    def blocos():
        for n, d in itens:
            c = zlib.compress(d, 9)
            if len(c) >= len(d):
                c = d
            yield n.encode("gbk"), len(d), c, None
    _gravar(path, BS._Modelo(CAB, rodape()), blocos())


def conteudo(path):
    with Pck(path) as p:
        return {p.name(e): p.read(e) for e in p.entries}, [p.name(e) for e in p.entries]


def _salvar(im, fmt, **kw):
    b = io.BytesIO()
    im.save(b, fmt, **kw)
    return b.getvalue()


def dds(w, h, alfa=128):
    from PIL import Image
    return _salvar(Image.new("RGBA", (w, h), (200, 30, 40, alfa)), "DDS")


def tga(w, h, rle=False, alfa=255):
    from PIL import Image
    return _salvar(Image.new("RGBA", (w, h), (7, 8, 9, alfa)), "TGA", **({"compression": "tga_rle"} if rle else {}))


def imagem(fmt, w=6, h=5):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (w, h), (200, 30, 40)).save(b, fmt)
    return b.getvalue()


def montar_cenario(t):
    """base de partida, servidor de referência e saída da montagem para os 4 pacotes."""
    base, srv, fin = (os.path.join(t, d) for d in ("base", "srv", "final"))
    for d in (base, srv, fin):
        os.makedirs(d)
    grande = os.urandom(3000)  # incompressível: força várias partes com PARTE_MAX pequeno
    b_surf = [("surfaces\\igual.dds", dds(8, 8)),
              ("surfaces\\guardada.tga", tga(4, 4)),
              ("surfaces\\trocada.dds", dds(16, 16)),
              ("surfaces\\rle.tga", tga(5, 3, rle=True)),
              ("surfaces\\tela.jpg", imagem("JPEG")),
              ("surfaces\\icone.png", imagem("PNG")),
              ("surfaces\\sobra.dds", dds(4, 4)),
              ("surfaces\\editada.dds", dds(8, 8)),
              ("surfaces\\grande.bin", grande)]
    s_surf = [("surfaces\\igual.dds", dds(8, 8)), ("surfaces\\guardada.tga", tga(4, 4) + b"x"),
              ("surfaces\\so_srv.dds", dds(4, 4)), ("surfaces\\editada.dds", dds(8, 8) + b"s")]
    f_surf = [("surfaces\\igual.dds", dds(8, 8)), ("surfaces\\guardada.tga", tga(4, 4)),
              ("surfaces\\trocada.dds", b"arte do tema"), ("surfaces\\rle.tga", b"tema"),
              ("surfaces\\tela.jpg", b"tema"), ("surfaces\\icone.png", b"tema"),
              ("surfaces\\editada.dds", b"editada pelo tema"), ("surfaces\\grande.bin", grande)]
    b_if = [("interfaces\\a.xml", b"<a/>"), ("interfaces\\layout.xml", b"<layout original/>")]
    s_if = [("interfaces\\a.xml", b"<a/>")]
    f_if = [("interfaces\\a.xml", b"<a/>"), ("interfaces\\layout.xml", b"<layout ajustado/>")]
    b_gfx = [("gfx\\x.gfx", b"efeito base"), ("gfx\\y.gfx", b"igual")]
    s_gfx = [("gfx\\y.gfx", b"igual"), ("gfx\\x.gfx", b"efeito do servidor")]
    f_gfx = [("gfx\\x.gfx", b"efeito base"), ("gfx\\y.gfx", b"igual")]
    b_tr = [("trees\\t1.dds", dds(4, 4)), ("trees\\t2.dds", dds(8, 8))]
    s_tr = [("trees\\t1.dds", dds(4, 4))]
    for d, itens in ((base, (b_surf, b_if, b_gfx, b_tr)), (srv, (s_surf, s_if, s_gfx, s_tr))):
        for p, it in zip(BS.PACOTES, itens):
            pck(os.path.join(d, p), it)
    finais = {}
    for p, it in zip(BS.PACOTES[:3], (f_surf, f_if, f_gfx)):
        finais[p] = os.path.join(fin, p)
        pck(finais[p], it)
    return base, srv, finais


def main():
    t = tempfile.mkdtemp(prefix="testar_base_")
    BS.PARTE_MAX = 1000
    try:
        base, srv, finais = montar_cenario(t)
        carimbos = {p: os.stat(p).st_mtime_ns for d in (base, srv) for p in
                    (os.path.join(d, n) for n in BS.PACOTES)}
        dados = os.path.join(t, "dados")
        rel = BS.gerar(base, srv, finais, dados, "ASSINATURA", "v9.9.9", guardar=["surfaces\\editada.dds"],
                       log=lambda *_: None)
        ok(all(os.stat(p).st_mtime_ns == c for p, c in carimbos.items()), "origens intocadas na geração")
        cl = {bytes.fromhex(n).decode("gbk").lower(): c for n, _t, _s, c, _o, _g in BS.ler_lista(dados, "surfaces.pck")}
        ok(cl["surfaces\\igual.dds"] == "s", "igual ao servidor: só na lista")
        ok(cl["surfaces\\guardada.tga"] == "d", "diferente do servidor e usada como está: guardada")
        ok(cl["surfaces\\trocada.dds"] == "m", "substituída pelo tema: molde")
        ok(cl["surfaces\\sobra.dds"] == "m", "removida pela montagem: molde (a entrada continua existindo)")
        ok(cl["surfaces\\editada.dds"] == "d", "pedida em 'guardar': guardada")
        ok("surfaces\\editada.dds" in rel["surfaces.pck"]["antes_das_edicoes"],
           "relatório lista as texturas de antes das edições")
        clg = {bytes.fromhex(n).decode("gbk").lower(): c for n, _t, _s, c, _o, _g in BS.ler_lista(dados, "gfx.pck")}
        ok(clg == {"gfx\\x.gfx": "d", "gfx\\y.gfx": "s"}, "gfx: guardada e igual ao servidor")
        clt = {bytes.fromhex(n).decode("gbk").lower(): c for n, _t, _s, c, _o, _g in BS.ler_lista(dados, "trees.pck")}
        ok(clt == {"trees\\t1.dds": "s", "trees\\t2.dds": "d"}, "trees: a própria base é a saída")
        meta = BS.conferir(dados)
        ok(len(meta["pacotes"]["surfaces.pck"]["partes"]) > 1, "dados divididos em partes")
        ok(all(os.path.getsize(os.path.join(dados, n)) <= BS.PARTE_MAX
               for n in os.listdir(dados) if ".dados." in n), "cada parte dentro do limite")
        ok(meta["servidor"] == {"assinatura": "ASSINATURA", "versao": "v9.9.9"}, "base.json guarda o servidor")

        # moldes
        from PIL import Image

        def rgba(b):
            im = Image.open(io.BytesIO(b))
            return im.size, im.format, im.convert("RGBA").getextrema()

        o = dds(16, 16)
        m = BS.molde("a.dds", o)
        ok(len(m) == len(o) and m[:128] == o[:128] and rgba(m)[2][3] == (0, 0) and rgba(m)[2][0] == (0, 0),
           "molde dds transparente: mesmo cabeçalho e tamanho, preto e com alfa zero")
        o = dds(16, 16, alfa=255)
        m = BS.molde("a.dds", o)
        ok(len(m) == len(o) and rgba(m)[2][3] == (255, 255) and rgba(m)[2][0] == (0, 0),
           "molde dds opaco: preto opaco (a montagem confere a transparência)")
        o = tga(4, 4)
        m = BS.molde("a.tga", o)
        ok(m[:18] == o[:18] and len(m) == len(o) and rgba(m)[2] == ((0, 0), (0, 0), (0, 0), (255, 255)),
           "molde tga cru opaco: mesmo cabeçalho, preto opaco")
        m = BS.molde("a.tga", tga(5, 3, rle=True, alfa=10))
        ok(m is not None and rgba(m)[0] == (5, 3) and rgba(m)[2][3] == (0, 0), "molde tga RLE transparente: legível, alfa zero")
        ok(BS.molde("a.dds", b"DDS " + bytes(10)) == b"", "imagem ilegível: vazio (a montagem não pode depender dela)")
        for ext, fmt in (("png", "PNG"), ("jpg", "JPEG")):
            im = Image.open(io.BytesIO(BS.molde("a." + ext, imagem(fmt))))
            ok(im.size == (6, 5) and im.format == fmt and im.convert("L").getextrema()[1] <= 8,
               f"molde {ext}: mesmo tamanho e formato, preto")
        ok(BS.molde("a.xml", b"<x/>") == b"", "molde de outro tipo: vazio")

        # recriação
        saida = os.path.join(t, "recriada")
        r = BS.recriar(dados, srv, saida, log=lambda *_: None)
        ok(not r["reaproveitada"] and not r["avisos"], "recriada sem avisos com o servidor de referência")
        for p in BS.PACOTES:
            orig, ordem_o = conteudo(os.path.join(base, p))
            rec, ordem_r = conteudo(os.path.join(saida, p))
            ok(ordem_o == ordem_r, f"{p}: mesmas entradas, na mesma ordem")
            cls = {bytes.fromhex(n).decode("gbk").lower(): c for n, _t, _s, c, _o, _g in BS.ler_lista(dados, p)}
            ok(all(rec[n] == orig[n] for n in orig if cls[n] != "m"), f"{p}: conteúdo igual (fora os moldes)")
        rec, _ = conteudo(os.path.join(saida, "surfaces.pck"))
        ok(rec["surfaces\\trocada.dds"] == BS.molde("x.dds", dds(16, 16)), "molde na base recriada")
        with open(os.path.join(saida, "surfaces.pck"), "rb") as f, open(os.path.join(base, "surfaces.pck"), "rb") as g:
            ok(f.read(12)[:4] == g.read(12)[:4], "cabeçalho guardado")
        r = BS.recriar(dados, srv, saida, log=lambda *_: None)
        ok(r["reaproveitada"], "reaproveitada sem mudança")

        # servidor atualizado e entrada que sumiu
        srv2 = os.path.join(t, "srv2")
        shutil.copytree(srv, srv2)
        pck(os.path.join(srv2, "surfaces.pck"), [("surfaces\\igual.dds", dds(8, 8) + b"novo")])
        pck(os.path.join(srv2, "trees.pck"), [("trees\\outra.dds", dds(4, 4))])  # t1 sumiu
        r = BS.recriar(dados, srv2, saida, log=lambda *_: None)
        av = " | ".join(r["avisos"])
        ok("igual.dds mudou no servidor" in av, "aviso: entrada igual ao servidor que mudou (segue o servidor)")
        ok("t1.dds sumiu do servidor" in av, "aviso: entrada que sumiu do servidor (fica de fora)")
        rec, _ = conteudo(os.path.join(saida, "surfaces.pck"))
        ok(rec["surfaces\\igual.dds"] == dds(8, 8) + b"novo", "a entrada mudada segue o servidor")
        rec, ordem = conteudo(os.path.join(saida, "trees.pck"))
        ok(ordem == ["trees\\t2.dds"], "a entrada que sumiu fica de fora")
        mud = BS.comparar_servidor(dados, srv2)
        ok(("surfaces.pck", "surfaces\\igual.dds", "mudou") in mud and ("trees.pck", "trees\\t1.dds", "sumiu") in mud,
           "comparar_servidor lista as entradas mudadas e as que sumiram")

        # dados alterados
        parte = os.path.join(dados, meta["pacotes"]["surfaces.pck"]["partes"][0])
        with open(parte, "r+b") as f:
            b = f.read(1)
            f.seek(0)
            f.write(bytes([b[0] ^ 1]))
        try:
            BS.recriar(dados, srv, saida, log=lambda *_: None)
            ok(False, "dados alterados: recusa")
        except BS.ErroBase as ex:
            ok("não conferem" in str(ex), "dados alterados: recusa antes de gravar")

        # assinatura diferente: o comando para antes de gravar qualquer coisa
        import argparse
        import tema_yakuza as TY

        class MontagemFalsa:
            def __init__(self, origem):
                pass

            def camada_servidor(self):
                return "OUTRA"

            def fechar(self):
                pass

        guardado = (TY.Montagem, TY.versoes_publicadas, TY.ler_versao, TY.PJ.BASE_DADOS)
        TY.Montagem, TY.versoes_publicadas = MontagemFalsa, lambda: ["v9.9.9"]
        TY.ler_versao = lambda v: {"servidor": {"assinatura": "ASSINATURA"}}
        TY.PJ.BASE_DADOS = os.path.join(t, "dados_cmd")
        try:
            TY.cmd_base(argparse.Namespace(acao="gerar", de=base, origem=srv, substituir=False, final=None))
            ok(False, "assinatura diferente: recusa")
        except SystemExit as ex:
            ok("não tem a assinatura" in str(ex) and not os.path.exists(TY.PJ.BASE_DADOS),
               "assinatura diferente: recusa sem gravar nada")
        finally:
            TY.Montagem, TY.versoes_publicadas, TY.ler_versao, TY.PJ.BASE_DADOS = guardado

        # destino com conteúdo
        try:
            BS.gerar(base, srv, finais, dados, "A", "v", log=lambda *_: None)
            ok(False, "geração não sobrescreve")
        except BS.ErroBase:
            ok(True, "geração não sobrescreve um pacote de dados que já existe")
    finally:
        shutil.rmtree(t, ignore_errors=True)
    print()
    if FALHAS:
        print(f"{len(FALHAS)} falha(s)")
        sys.exit(1)
    print("todos os testes da base passaram")


if __name__ == "__main__":
    main()
