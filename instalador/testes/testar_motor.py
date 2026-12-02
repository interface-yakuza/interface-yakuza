"""Testes do motor com pacotes pequenos, em uma pasta temporária. Não toca no jogo nem nos pacotes do tema.

    python testar_motor.py
"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
PROJETO = os.path.dirname(INST)
sys.path.insert(0, INST)
sys.path.insert(0, PROJETO)  # yakuza-pw (projeto.py)
sys.path.insert(0, os.path.join(INST, "motor"))
import _base  # noqa: E402,F401
import projeto as PJ  # noqa: E402
import camadas as C  # noqa: E402
import conteudo as CT  # noqa: E402
import estado as E  # noqa: E402
import gerar_conteudo as G  # noqa: E402
import launcher as L  # noqa: E402
import modulos as M  # noqa: E402
import montar as MT  # noqa: E402
import nucleo as N  # noqa: E402
import precondicoes as P  # noqa: E402
import radar as R  # noqa: E402
import resolucao as RS  # noqa: E402
import pck  # noqa: E402

class _Modelo:
    """Cabeçalho e rodapé de um .pck do jogo (os mesmos bytes de um pacote publicado), sem depender de distribuicao\\:
    um clone do repositório não tem as versões publicadas."""
    _desc = b"\0\0\0\0Angelica File Package, Perfect World."
    _rodape = bytes.fromhex("eefefdfd02000200") + bytes(4) + _desc + bytes(252 - len(_desc)) \
        + bytes.fromhex("00000000efbe0df0") + bytes(4) + bytes.fromhex("02000200")

    def __enter__(self):
        import io
        self.f = io.BytesIO(bytes.fromhex("ef23ca4d00000000b789a056"))
        self.footer = bytearray(self._rodape)
        return self

    def __exit__(self, *exc):
        pass
CONFIG = b"[THE CLASSIC GAMES LAUNCHER]\r\nLAUNCHER_LANGUAGE=PT\r\nLAST_GAME=1\r\n"
falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def sha(p):
    return E.sha_arquivo(p) if os.path.isfile(p) else None


def foto(jogo):
    r = {n: (sha(os.path.join(jogo, n)), os.stat(os.path.join(jogo, n)).st_mtime_ns) for n in P.PACOTES}
    c = L.caminho(jogo)
    r["config.ini"] = sha(c)
    return r


def conteudo_foto(f):
    return {k: (v[0] if isinstance(v, tuple) else v) for k, v in f.items()}


def dados(nome, versao, n=400):
    """Conteúdo que varia por nome e versão; parte compressível, parte não."""
    h = hashlib.sha256(f"{nome}|{versao}".encode()).digest()
    return (h * 8 + f"{nome} {versao} ".encode("utf-8") * 40)[:n + h[0]]


def mapa_xml(v):
    x, y, w = {"compacto": (253, 8, 180), "original": (307, 6, 128)}.get(v[2:], (199, 10, 232))
    return b"\xff\xfe" + (f'<DIALOG Name="Win_Map" Width="440"><!--{v}--><IMAGEPICTURE Name="cover" x="1" y="1"/>'
                          f'<IMAGEPICTURE Name="Hide_2" x="{x}" y="{y}" Width="{w}" Height="{w}"/></DIALOG>'
                          ).encode("utf-16-le")


def gravar_pck(path, itens):
    with _Modelo() as m:
        pck.gravar_novo(path, [(k.encode("gbk"), v) for k, v in itens.items()], m)


def fazer_servidor(base, atualizacao=0):
    os.makedirs(os.path.join(base, "data"))
    for n, total in (("surfaces", 300), ("interfaces", 120), ("gfx", 200), ("trees", 150)):
        itens = {f"{n}\\pasta\\arq{i:03d}.dat": dados(f"{n}{i}", "srv") for i in range(total)}
        if n == "surfaces":
            itens["surfaces\\完美按钮\\任务.png"] = dados("chines", "srv")
            itens["surfaces\\ingame\\minimapdir.tga"] = dados("letras", "srv")
        if n == "interfaces":
            itens["interfaces\\map.xml"] = mapa_xml("srv")
        if atualizacao:  # o servidor mexeu em arquivos que o tema não toca e acrescentou outros
            for i in range(100, 103):
                itens[f"{n}\\pasta\\arq{i:03d}.dat"] = dados(f"{n}{i}", f"srv{atualizacao}", 700)
            itens[f"{n}\\pasta\\novo_do_servidor.dat"] = dados("ns", "srv")
            if n == "interfaces":  # entrada que a versão tem igual ao servidor (o tema não mexe)
                itens["interfaces\\pasta\\arq045.dat"] = dados("interfaces45", f"srv{atualizacao}", 700)
        gravar_pck(os.path.join(base, n + ".pck"), itens)
    with open(os.path.join(base, "data", "elements.data"), "wb") as f:
        f.write(bytes.fromhex("91000030") + b"x" * 100)
    open(os.path.join(base, "ElementClient.exe"), "wb").close()


def fazer_versao(base, servidor, v):
    os.makedirs(base)
    for n in ("surfaces", "gfx", "trees"):
        with pck.Pck(os.path.join(servidor, n + ".pck")) as b:
            trocas = {f"{n}\\pasta\\arq{i:03d}.dat": dados(f"{n}{i}", v, 900) for i in range(0, 20)}
            novos = [(f"{n}\\yakuza\\novo{i}.dat".encode(), dados(f"novo{n}{i}", v)) for i in range(5)]
            if n == "surfaces":
                trocas["surfaces\\完美按钮\\任务.png"] = dados("chines", v)
                trocas["surfaces\\ingame\\minimapdir.tga"] = dados("letras", v)
                novos.append(("surfaces\\yakuza\\按钮.png".encode("gbk"), dados("nc", v)))
            pck.gravar_com_trocas(os.path.join(base, n + ".pck"), b, trocas, novos)
    itens = {f"interfaces\\pasta\\arq{i:03d}.dat": dados(f"interfaces{i}", v) for i in range(40)}
    itens.update({f"interfaces\\pasta\\arq{i:03d}.dat": dados(f"interfaces{i}", "srv") for i in range(40, 50)})
    itens["interfaces\\map.xml"] = mapa_xml(v)
    gravar_pck(os.path.join(base, "interfaces.pck"), itens)


EFEITOS = ["um", "dois"]


def efeitos():
    """As entradas que a versão muda no gfx.pck, em dois efeitos."""
    nomes = [f"gfx\\pasta\\arq{i:03d}.dat" for i in range(20)] + [f"gfx\\yakuza\\novo{i}.dat" for i in range(5)]
    return [{"id": "um", "nome": "Um", "texto": "", "arquivos": nomes[:8]},
            {"id": "dois", "nome": "Dois", "texto": "", "arquivos": nomes[8:]}]


def ligar_opcionais(pasta):
    """Minimapa grande e opcionais ligados por padrão no conteúdo de teste. Devolve os padrões de verdade."""
    p = os.path.join(pasta, "conteudo.json")
    d = E.ler_json(p)
    reais = {k: v["padrao"] for k, v in d["opcoes"].items()}
    d["opcoes"]["minimapa"]["padrao"] = "grande"
    d["opcoes"]["trees"]["padrao"] = True
    d["opcoes"]["gfx"]["padrao"] = list(d["opcoes"]["gfx"]["valores"])
    E.gravar_json(p, d)
    return reais


class Cena:
    """Servidor, versão publicada, conteúdo do instalador e uma pasta de jogo limpa, em uma pasta temporária."""

    def __init__(self, raiz):
        self.raiz = raiz
        self.srv = os.path.join(raiz, "servidor")
        fazer_servidor(self.srv)
        self.dist = os.path.join(raiz, "dist")
        os.makedirs(self.dist)
        self.ct = {}
        for v in ("v1", "v2"):
            d = os.path.join(self.dist, v)
            fazer_versao(d, self.srv, v)
            E.gravar_json(os.path.join(d, "versao.json"), {"pacotes": {"interfaces.pck": {
                "sha256": sha(os.path.join(d, "interfaces.pck"))}}})
            mini = {t: {"map.xml": mapa_xml(v + t), "minimapdir.tga": dados("letras", v + t)}
                    for t in ("compacto", "original")}
            G.gerar(d, self.srv, os.path.join(raiz, "ct_" + v), versao=v, minimapas=mini, log=lambda *_: None, efeitos=efeitos())
            self.padroes = ligar_opcionais(os.path.join(raiz, "ct_" + v))
            self.ct[v] = CT.Conteudo(os.path.join(raiz, "ct_" + v))
        self.n = 0

    def jogo(self, config=CONFIG, servidor=None):
        self.n += 1
        acima = os.path.join(self.raiz, f"j{self.n}")
        j = os.path.join(acima, "The Classic PW 1.2.6")
        shutil.copytree(servidor or self.srv, j)
        if config is not None:
            with open(os.path.join(acima, "config.ini"), "wb") as f:
                f.write(config)
        return j

    def motor(self, jogo, v="v1", **k):
        k.setdefault("processos", [])
        return N.Motor(jogo, self.ct[v], os.path.join(self.raiz, "estado"), **k)


def entradas(path):
    with open(path, "rb") as f:
        t = C.Tabela(f)
        return {n: C.ler_entrada(f, t, n) for n in t.indice}


def erro(f):
    try:
        f()
        return None
    except N.ErroMotor as ex:
        return ex.codigo


def igual_publicado(cena, jogo, v="v1", tam="grande", pacotes=P.PACOTES):
    for n in pacotes:
        a, b = entradas(os.path.join(jogo, n)), entradas(os.path.join(cena.dist, v, n))
        if tam != "grande":
            if n == "surfaces.pck":
                b["surfaces\\ingame\\minimapdir.tga"] = dados("letras", v + tam)
            if n == "interfaces.pck":
                b["interfaces\\map.xml"] = mapa_xml(v + tam)
        if a != b:
            return False
        pck.Pck(os.path.join(jogo, n)).close()  # o leitor do projeto também abre
    return True


def t_camadas(cena):
    print("1) Gravação por acréscimo")
    j = cena.jogo()
    p = os.path.join(j, "surfaces.pck")
    antes = open(p, "rb").read()
    cam = CT.camada_de_arquivos("x", {"surfaces\\ingame\\minimapdir.tga": b"abc" * 99, "surfaces\\novo.x": b"\x01\x02"})
    r = C.acrescentar(p, cam.itens)
    d = open(p, "rb").read()
    ok(d[:4] == antes[:4] and d[8:len(antes)] == antes[8:], "nada do arquivo original foi sobrescrito (fora o tamanho)")
    ok(struct.unpack("<I", d[4:8])[0] == len(d) == r["fim"], "tamanho no cabeçalho atualizado")
    ok((r["novas"], r["trocadas"]) == (1, 1), "conta novas e trocadas")
    C.truncar(p, len(antes), antes[:12])
    ok(open(p, "rb").read() == antes, "truncar devolve byte a byte")
    # revisão de segurança v1.2.0 (B5): entrada cujo zlib descomprime para mais que o tamanho da tabela
    import zlib as Z
    bomba_dados = Z.compress(b"\0" * (4 * 2**20), 9)
    cam_b = CT.Camada("bomba", "x", [("surfaces\\bomba.dat".encode(), len(bomba_dados) + 4000, len(bomba_dados), lambda: bomba_dados)], {})
    C.acrescentar(p, cam_b.itens)
    with open(p, "rb") as f:
        t_b = C.Tabela(f)
        try:
            C.ler_entrada(f, t_b, "surfaces\\bomba.dat")
            ok(False, "entrada que descomprime além do tamanho da tabela é recusada")
        except pck.PckError as ex:
            ok("tamanho" in str(ex), "entrada que descomprime além do tamanho da tabela é recusada sem descomprimir tudo")
    C.truncar(p, len(antes), antes[:12])
    r = C.acrescentar(p, cam.itens, remover=["SURFACES\\pasta\\arq007.dat", "surfaces\\nao_existe.dat"])
    e = entradas(p)
    ok(r["removidas"] == 1 and "surfaces\\pasta\\arq007.dat" not in e and "surfaces\\pasta\\arq008.dat" in e
       and e["surfaces\\novo.x"] == b"\x01\x02", "a camada tira da tabela o que foi pedido (o que não existe é ignorado)")
    C.truncar(p, len(antes), antes[:12])
    ok(open(p, "rb").read() == antes and "surfaces\\pasta\\arq007.dat" in entradas(p),
       "truncar devolve a entrada removida, byte a byte")
    try:
        C.acrescentar(p, cam.itens, remover=["surfaces\\novo.x"])
        ok(False, "acrescentar e remover a mesma entrada é recusado")
    except pck.PckError:
        ok(open(p, "rb").read() == antes, "acrescentar e remover a mesma entrada é recusado")
    lim = C.LIMITE_PCK
    C.LIMITE_PCK = len(antes) + 100
    try:
        C.acrescentar(p, cam.itens)
        ok(False, "limite de 2 GB conferido")
    except pck.PckError as ex:
        ok("2 GB" in str(ex) and open(p, "rb").read() == antes, "limite de 2 GB conferido antes de gravar")
    finally:
        C.LIMITE_PCK = lim


def t_instalar(cena):
    print("2) Instalar, trocar e desfazer")
    j = cena.jogo()
    f0 = foto(j)
    r = cena.motor(j).aplicar()
    ok(r["ok"] and igual_publicado(cena, j), "instalar = publicado, entrada por entrada")
    ok(r["opcoes"] == {"minimapa": "grande", "tela": "", "gfx": EFEITOS, "trees": True}, "padrões")
    ok(open(L.caminho(j), "rb").read() == CONFIG + b"NO_UPDATE_INTERFACES_PCK_PW126=true\r\n"
       b"NO_UPDATE_SURFACES_PCK_PW126=true\r\n", "config.ini: só as duas linhas a mais")
    f1 = foto(j)
    r = cena.motor(j).aplicar()
    ok(r["alterados"] == [] and foto(j) == f1, "aplicar de novo não regrava nada")
    tam = {}
    for volta in range(3):
        for t in ("compacto", "original", "grande"):
            r = cena.motor(j).aplicar({"minimapa": t, "gfx": EFEITOS, "trees": True})
            ok(r["alterados"] == ["surfaces.pck", "interfaces.pck"] and igual_publicado(cena, j, tam=t),
               f"volta {volta + 1}: {t}, e só os pacotes do mapa mudam") if volta == 0 else None
            tam.setdefault(t, set()).add(tuple(sorted((n, sha(os.path.join(j, n))) for n in P.PACOTES)))
    ok(all(len(v) == 1 for v in tam.values()), "trocas repetidas dão sempre o mesmo arquivo (não crescem)")
    ok(conteudo_foto(foto(j)) == conteudo_foto(f1), "voltar ao grande = logo depois da instalação")
    cena.motor(j).aplicar({"minimapa": "compacto", "gfx": [], "trees": True})
    ok(foto(j)["gfx.pck"] == f0["gfx.pck"], "desligar o gfx devolve o gfx.pck (bytes e data)")
    r = cena.motor(j).desfazer()
    ok(foto(j) == f0 and not r["nao_alterados"], "desfazer devolve tudo byte a byte, com datas e config.ini")
    m = cena.motor(j)
    ok(not m.est.ler() and not os.listdir(m.est.originais), "desfazer não deixa estado nem cópias")
    ok(cena.motor(j).desfazer()["ok"], "desfazer sem nada instalado não faz nada")
    j = cena.jogo()
    g = foto(j)["gfx.pck"]
    cena.motor(j).aplicar({"gfx": []})
    ok(foto(j)["gfx.pck"] == g, "instalar sem o gfx não toca no gfx.pck")


def t_efeitos(cena):
    print("2b) Efeitos escolhidos um a um")
    ok(cena.padroes == {"minimapa": "original", "tela": "", "gfx": [], "trees": False}, "padrões de verdade: minimapa original, efeitos e árvores desligados")
    j = cena.jogo()
    f0 = foto(j)
    srv, pub = entradas(os.path.join(cena.srv, "gfx.pck")), entradas(os.path.join(cena.dist, "v1", "gfx.pck"))
    for ids in (["um"], ["dois"], ["um", "dois"], ["dois"], []):
        cena.motor(j).aplicar({"gfx": ids})
        esp = dict(srv)
        for e in efeitos():
            if e["id"] in ids:
                esp.update({n: pub[n] for n in e["arquivos"]})
        ok(entradas(os.path.join(j, "gfx.pck")) == esp, f"efeitos {ids or 'nenhum'}: só as entradas deles mudam")
    ok(foto(j)["gfx.pck"] == f0["gfx.pck"], "nenhum efeito: gfx.pck byte a byte como antes")
    cena.motor(j).aplicar({"gfx": ["dois", "um"]})
    f1 = foto(j)
    r = cena.motor(j).aplicar({"gfx": ["um", "dois"]})
    ok(r["alterados"] == [] and foto(j) == f1 and r["opcoes"]["gfx"] == EFEITOS, "a ordem da lista não importa")
    for ruim in (["outro"], ["um", "um"], "um", True, None, [1]):
        ok(erro(lambda: cena.motor(j).aplicar({"gfx": ruim})) == "opcao_invalida", f"lista inválida: {ruim!r}")
    m = cena.motor(j)
    for antigo, novo in ((True, EFEITOS), (False, []), (["um", "sumiu"], ["um"])):
        st = m.est.ler()
        st["opcoes"]["gfx"] = antigo
        E.gravar_json(m.est.arq, st)
        ok(cena.motor(j).situacao()["opcoes"]["gfx"] == novo, f"opção guardada {antigo!r} vale {novo}")
        r = cena.motor(j).aplicar()
        ok(r["opcoes"]["gfx"] == novo, "e é aplicada assim")
    cena.motor(j).desfazer()
    ok(foto(j) == f0, "desfazer")
    itens, _r, _m = G.diferencas(os.path.join(cena.dist, "v1", "gfx.pck"), os.path.join(cena.srv, "gfx.pck"))

    def para(f):
        try:
            f()
        except SystemExit:
            return True
    ps = os.path.join(cena.srv, "gfx.pck")
    ok(len(G.so_dos_efeitos(itens, efeitos(), ps)) == 25, "montagem: só as entradas dos efeitos")
    ok(para(lambda: G.so_dos_efeitos(itens, efeitos()[:1], ps)), "montagem: entrada diferente sem efeito para tudo")
    extra = efeitos() + [{"id": "x", "arquivos": ["gfx\\pasta\\arq150.dat"]}]
    ok(para(lambda: G.so_dos_efeitos(itens, extra, ps)), "montagem: entrada de efeito igual à do servidor para tudo")
    igual = itens + [("gfx\\pasta\\arq150.dat", b"", 1, 1, 0, hashlib.sha1(srv["gfx\\pasta\\arq150.dat"]).hexdigest())]
    ok(len(G.so_dos_efeitos(igual, efeitos(), ps)) == 25, "montagem: entrada com o conteúdo do servidor fica de fora")


def t_pre(cena):
    print("3) Pré-condições")
    j = cena.jogo()
    f0 = foto(j)
    ab = [(1, "ElementClient.exe", os.path.join(j, "ElementClient.exe"))]
    ok(erro(lambda: cena.motor(j, processos=ab).aplicar()) == "jogo_aberto", "jogo aberto")
    ok(erro(lambda: cena.motor(j, processos=[(1, "ElementClient.exe", "")]).aplicar()) == "jogo_aberto",
       "cliente sem caminho conhecido conta como aberto")
    outro = [(1, "ElementClient.exe", r"C:\Outro\ElementClient.exe")]
    ok(cena.motor(j, processos=outro).conferir()["alterar"] == list(P.PACOTES), "outra instalação aberta não impede")
    la = [(1, "The Classic Games Launcher.exe", os.path.join(os.path.dirname(j), "The Classic Games Launcher.exe"))]
    ok("launcher" in cena.motor(j, processos=la).conferir()["avisos"][0], "launcher aberto avisa")
    vazia = os.path.join(cena.raiz, "vazia")
    os.makedirs(vazia)
    ok(erro(lambda: cena.motor(vazia).aplicar()) == "pasta_errada", "pasta errada")
    with open(os.path.join(j, "data", "elements.data"), "r+b") as f:
        f.write(b"\x99")
    ok(erro(lambda: cena.motor(j).aplicar()) == "outra_versao", "outra versão do jogo")
    with open(os.path.join(j, "data", "elements.data"), "r+b") as f:
        f.write(b"\x91")
    livre = shutil.disk_usage
    P.shutil.disk_usage = lambda p: type("U", (), {"free": 1000})()
    ok(erro(lambda: cena.motor(j).aplicar()) == "sem_espaco", "sem espaço")
    P.shutil.disk_usage = livre
    ok(foto(j) == f0, "nenhum arquivo alterado nos casos acima")
    with open(os.path.join(j, "trees.pck"), "r+b") as f:
        f.truncate(5000)
    f1 = foto(j)
    ok(erro(lambda: cena.motor(j).aplicar()) == "pacote_invalido" and foto(j) == f1, "pacote danificado")
    j = cena.jogo()
    itens = entradas(os.path.join(j, "surfaces.pck"))
    for k in list(itens)[50:250]:
        itens[k] = itens[k] + b"outra interface"
    gravar_pck(os.path.join(j, "surfaces.pck"), itens)
    f1 = foto(j)
    ok(erro(lambda: cena.motor(j).aplicar()) == "base_estranha" and foto(j) == f1, "outra interface instalada")
    j = cena.jogo()
    os.link(os.path.join(j, "gfx.pck"), os.path.join(cena.raiz, "vinculo.pck"))
    ok(erro(lambda: cena.motor(j).aplicar()) == "arquivo_vinculado", "arquivo com hardlink é recusado")
    j = cena.jogo()
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = ctypes.c_void_p
    hh = k32.CreateFileW(os.path.join(j, "gfx.pck"), 0x80000000, 1, None, 3, 0, None)  # só leitura compartilhada
    ok(erro(lambda: cena.motor(j).aplicar()) == "arquivo_em_uso", "pacote em uso por outro programa")
    k32.CloseHandle(ctypes.c_void_p(hh))
    os.chmod(os.path.join(j, "gfx.pck"), 0o444)
    ok(erro(lambda: cena.motor(j).aplicar()) == "somente_leitura", "pacote somente leitura")
    os.chmod(os.path.join(j, "gfx.pck"), 0o666)
    sem = cena.jogo()
    usuario = os.environ["USERNAME"]
    nega = lambda: subprocess.run(["icacls", sem, "/deny", f"{usuario}:(OI)(CI)(WD,AD,WA,WEA,DE,DC)"], capture_output=True)
    libera = lambda: subprocess.run(["icacls", sem, "/remove:d", usuario], capture_output=True)
    f1 = foto(sem)
    nega()
    c = erro(lambda: cena.motor(sem).aplicar())
    libera()
    ok(c == "sem_permissao" and foto(sem) == f1, "sem permissão: pede administrador e não altera nada")

    def para(p):
        if p == "depois:gfx.pck":
            raise N.Interrupcao()
    try:
        cena.motor(sem, gancho=para).aplicar()
    except N.Interrupcao:
        pass
    nega()
    c = erro(lambda: cena.motor(sem).recuperar())
    libera()
    cena.motor(sem).recuperar()
    ok(c == "sem_permissao" and foto(sem) == f1, "recuperação sem permissão também pede administrador")
    with N.trava(cena.motor(j).est.pasta):
        ok(erro(lambda: cena.motor(j).aplicar()) == "em_andamento", "duas operações ao mesmo tempo")
    ok(erro(lambda: cena.motor(j).aplicar({"minimapa": "gigante"})) == "opcao_invalida", "opção inválida")
    ok(erro(lambda: cena.motor(j).aplicar({"gfx": 1})) == "opcao_invalida", "valor de tipo errado")
    d = os.path.join(cena.raiz, "ct_ruim")
    shutil.copytree(cena.ct["v1"].pasta, d)
    with open(os.path.join(d, "tema", "gfx.pck.dados"), "r+b") as f:
        f.write(b"!!")
    m = N.Motor(j, CT.Conteudo(d), os.path.join(cena.raiz, "estado"), processos=[])
    f1 = foto(j)
    ok(erro(m.aplicar) == "conteudo_corrompido" and foto(j) == f1, "arquivo do instalador corrompido")


def t_servidor_novo(cena):
    print("4) Servidor mais novo e instalação manual anterior")
    srv2 = os.path.join(cena.raiz, "servidor2")
    if not os.path.isdir(srv2):
        fazer_servidor(srv2, atualizacao=1)
    j = cena.jogo(servidor=srv2)
    cena.ct["v1"].info["limite_base"] = 0.05
    cena.motor(j).aplicar()
    cena.ct["v1"].info["limite_base"] = 0.02
    for n in ("surfaces", "gfx", "trees"):
        e = entradas(os.path.join(j, n + ".pck"))
        ok(e[f"{n}\\pasta\\arq101.dat"] == dados(f"{n}101", "srv1", 700)
           and f"{n}\\pasta\\novo_do_servidor.dat" in e and e[f"{n}\\pasta\\arq005.dat"] == dados(f"{n}5", "v1", 900),
           f"{n}: mantém o que o servidor atualizou e aplica o tema")
    e = entradas(os.path.join(j, "interfaces.pck"))
    ok(e["interfaces\\pasta\\arq045.dat"] == dados("interfaces45", "srv1", 700)
       and "interfaces\\pasta\\novo_do_servidor.dat" in e and "interfaces\\pasta\\arq101.dat" not in e
       and e["interfaces\\pasta\\arq005.dat"] == dados("interfaces5", "v1"),
       "interfaces.pck: o que o tema não muda segue o servidor; o que a versão tirou sai; o tema é aplicado")
    j = cena.jogo()
    for n in P.PACOTES:
        shutil.copyfile(os.path.join(cena.dist, "v1", n), os.path.join(j, n))
    f0 = foto(j)
    r = cena.motor(j).aplicar({"minimapa": "compacto"})
    ok(any("já está com a interface Yakuza (igual à v1)" in a for a in r["avisos"]) and igual_publicado(cena, j, tam="compacto"),
       "por cima da instalação manual: aviso e resultado certo")
    cena.motor(j).desfazer()
    ok(foto(j) == f0, "desfazer volta à instalação manual")
    j = cena.jogo()
    cena.motor(j).aplicar({"minimapa": "compacto", "tela": "1920x1080"})
    f0 = foto(j)
    m = N.Motor(j, cena.ct["v1"], os.path.join(cena.raiz, "estado_outro"), processos=[])
    r = m.aplicar({"minimapa": "original"})
    ok(any("já está com a interface Yakuza" in a for a in r["avisos"]) and igual_publicado(cena, j, tam="original"),
       "estado perdido (Windows formatado): reconhece a própria interface e instala por cima")
    N.Motor(j, cena.ct["v1"], os.path.join(cena.raiz, "estado_outro"), processos=[]).desfazer()
    ok(foto(j) == f0, "e o desfazer volta ao que estava")


def t_registro(cena):
    print("4b) Registro fixo das versões publicadas (pacotes fora do disco)")
    reg = os.path.join(cena.raiz, "registro_interfaces.json")
    so_disco = G.interfaces_no_disco(cena.dist)
    ok(sorted(so_disco.values()) == ["v1", "v2"], "disco: as duas versões")
    ok(G.interfaces_conhecidas(cena.dist, reg) == so_disco, "sem registro: só o disco")
    G.atualizar_registro_interfaces(cena.dist, reg)
    assin_v1 = next(a for a, v in so_disco.items() if v == "v1")
    dist2 = os.path.join(cena.raiz, "dist_sem_v1")
    shutil.copytree(os.path.join(cena.dist, "v2"), os.path.join(dist2, "v2"))
    ok(G.interfaces_conhecidas(dist2, reg).get(assin_v1) == "v1", "v1 fora do disco continua conhecida pelo registro")
    E.gravar_json(reg, {"assinaturas": {assin_v1: "v0-antiga"}})
    ok(G.interfaces_conhecidas(cena.dist, reg)[assin_v1] == "v0-antiga", "o registro vence o disco na mesma assinatura")
    # ponta a ponta: conteúdo da v2 gerado sem a v1 no disco reconhece uma instalação manual da v1
    os.remove(reg)
    G.atualizar_registro_interfaces(cena.dist, reg)
    antigo = G.REGISTRO_INTERFACES
    G.REGISTRO_INTERFACES = reg
    try:
        mini = {t: {"map.xml": mapa_xml("v2" + t), "minimapdir.tga": dados("letras", "v2" + t)} for t in ("compacto", "original")}
        ct_dir = os.path.join(cena.raiz, "ct_v2_sem_v1")
        G.gerar(os.path.join(dist2, "v2"), cena.srv, ct_dir, versao="v2", minimapas=mini, log=lambda *_: None,
                efeitos=efeitos())
    finally:
        G.REGISTRO_INTERFACES = antigo
    ligar_opcionais(ct_dir)
    ct = CT.Conteudo(ct_dir)
    ok(ct.info["interfaces_conhecidas"].get(assin_v1) == "v1", "conteúdo gerado leva a versão que só está no registro")
    j = cena.jogo()
    for n in P.PACOTES:
        shutil.copyfile(os.path.join(cena.dist, "v1", n), os.path.join(j, n))
    r = N.Motor(j, ct, os.path.join(cena.raiz, "estado_registro"), processos=[]).aplicar()
    ok(any("igual à v1" in a for a in r["avisos"]), "instalação manual da v1 reconhecida sem a v1 no disco")


def t_interrupcao(cena):
    print("5) Interrupções em todos os pontos")
    def rodar(nome, preparar, operar, v_final=None):
        """Descobre os pontos da operação, interrompe em cada um e confere a volta e a repetição."""
        pontos = []
        j = cena.jogo()
        preparar(j)
        operar(j, lambda p: pontos.append(p))
        fim = conteudo_foto(foto(j))
        ruins, testados = [], 0
        alvo = sorted({i for i, p in enumerate(pontos) if not p.startswith("dados:")}
                      | {i for i, p in enumerate(pontos) if p.startswith("dados:") and i % 7 == 0})
        for i in alvo:
            j = cena.jogo()
            preparar(j)
            f0 = foto(j)
            cont = [0]

            def gancho(_p):
                cont[0] += 1
                if cont[0] - 1 == i:
                    raise N.Interrupcao()
            try:
                operar(j, gancho)
                ruins.append((i, "não interrompeu"))
                continue
            except N.Interrupcao:
                pass
            testados += 1
            m = cena.motor(j)
            if not m.est.operacao_pendente():
                ruins.append((i, pontos[i], "sem diário"))
                continue
            if m.recuperar() != "revertida" or foto(j) != f0 or m.avisos:
                ruins.append((i, pontos[i], "não voltou", m.avisos))
                continue
            operar(j, lambda p: None)
            if conteudo_foto(foto(j)) != fim:
                ruins.append((i, pontos[i], "repetição diferente"))
            shutil.rmtree(os.path.dirname(j), ignore_errors=True)
        ok(not ruins and testados > 5, f"{nome}: {testados} pontos, todos voltam byte a byte e podem repetir {ruins[:3]}")

    def inst(opc=None, v="v1"):
        return lambda j, g=lambda p: None: cena.motor(j, v, gancho=g).aplicar(opc)
    rodar("instalar", lambda j: None, inst({"minimapa": "compacto"}))
    rodar("trocar o mapa", inst({"minimapa": "compacto"}), inst({"minimapa": "original"}))
    rodar("desligar opcionais", inst(), inst({"gfx": [], "trees": False}))
    rodar("versão nova", inst({"minimapa": "compacto"}), inst(None, "v2"))
    rodar("desfazer", inst({"minimapa": "compacto"}), lambda j, g: cena.motor(j, gancho=g).desfazer())

    # confirmada mas não publicada: conclui em vez de reverter
    j = cena.jogo()
    m = cena.motor(j)
    pub = E.Estado._publicar
    E.Estado._publicar = lambda self, op: (_ for _ in ()).throw(N.Interrupcao())
    try:
        m.aplicar()
    except N.Interrupcao:
        pass
    E.Estado._publicar = pub
    m = cena.motor(j)
    ok(m.recuperar() == "concluida" and m.est.ler()["versao"] == "v1" and igual_publicado(cena, j),
       "interrompida depois da confirmação: conclui")

    # falha comum em um pacote: todos voltam na hora
    j = cena.jogo()
    f0 = foto(j)

    def quebra(p):
        if p == "antes:gfx.pck":
            raise OSError("disco com defeito")
    ok(erro(lambda: cena.motor(j, gancho=quebra).aplicar()) == "falha" and foto(j) == f0
       and not cena.motor(j).est.operacao_pendente(), "falha em um pacote devolve todos na hora")

    # o launcher troca um arquivo entre a queda e a recuperação
    j = cena.jogo()

    def para(p):
        if p == "depois:gfx.pck":
            raise N.Interrupcao()
    try:
        cena.motor(j, gancho=para).aplicar()
    except N.Interrupcao:
        pass
    srv2 = os.path.join(cena.raiz, "servidor2")
    shutil.copyfile(os.path.join(srv2, "gfx.pck"), os.path.join(j, "gfx.pck"))
    s = sha(os.path.join(j, "gfx.pck"))
    m = cena.motor(j)
    m.recuperar()
    ok(sha(os.path.join(j, "gfx.pck")) == s and any("gfx.pck" in a for a in m.avisos)
       and sha(os.path.join(j, "surfaces.pck")) == sha(os.path.join(cena.srv, "surfaces.pck")),
       "arquivo trocado pelo launcher depois da queda não é tocado; os outros voltam")


def t_launcher(cena):
    print("6) Launcher: config.ini, arquivos trocados, reparar e versão nova")
    j = cena.jogo()
    f0 = foto(j)
    cena.motor(j).aplicar({"minimapa": "compacto"})
    shutil.copyfile(os.path.join(cena.srv, "gfx.pck"), os.path.join(j, "gfx.pck"))
    s = cena.motor(j).situacao()
    ok(s["trocados"] == ["gfx.pck"], "situação mostra o que o launcher trocou")
    r = cena.motor(j).aplicar()
    ok(r["alterados"] == ["gfx.pck"] and igual_publicado(cena, j, tam="compacto"), "reparar só reaplica o que falta")
    shutil.copyfile(os.path.join(cena.srv, "gfx.pck"), os.path.join(j, "gfx.pck"))
    g = foto(j)["gfx.pck"]
    r = cena.motor(j).desfazer()
    f = foto(j)
    ok(f["gfx.pck"] == g and r["nao_alterados"] == ["gfx.pck"]
       and all(f[n] == f0[n] for n in ("surfaces.pck", "interfaces.pck", "trees.pck", "config.ini")),
       "desfazer não mexe no que o launcher trocou e devolve o resto")

    j = cena.jogo()
    cena.motor(j).aplicar()
    shutil.copyfile(os.path.join(cena.srv, "interfaces.pck"), os.path.join(j, "interfaces.pck"))
    r = cena.motor(j).aplicar()
    cena.motor(j).desfazer()
    ok(r["alterados"] == ["interfaces.pck"] and conteudo_foto(foto(j)) == conteudo_foto(f0),
       "interfaces.pck trocado: reparar e desfazer")

    j = cena.jogo()
    cena.motor(j).aplicar({"minimapa": "original", "trees": False})
    r = cena.motor(j, "v2").aplicar()
    ok(r["opcoes"] == {"minimapa": "original", "tela": "", "gfx": EFEITOS, "trees": False}
       and igual_publicado(cena, j, "v2", "original", ("surfaces.pck", "interfaces.pck", "gfx.pck")),
       "versão nova mantém as opções")
    j2 = cena.jogo()
    cena.motor(j2, "v2").aplicar({"minimapa": "original", "trees": False})
    ok(conteudo_foto(foto(j)) == conteudo_foto(foto(j2)), "versão nova por cima = instalação limpa (nada acumula)")
    cena.motor(j, "v2").desfazer()
    ok(foto(j)["surfaces.pck"][0] == f0["surfaces.pck"][0] and conteudo_foto(foto(j)) == conteudo_foto(f0),
       "desfazer depois da versão nova volta ao original do servidor")

    for nome, cfg in (("já ligadas", CONFIG + b"NO_UPDATE_INTERFACES_PCK_PW126=true\r\nNO_UPDATE_SURFACES_PCK_PW126=true\r\n"),
                      ("em false", b"[X]\r\nNO_UPDATE_SURFACES_PCK_PW126=false\r\nA=1\r\nNO_UPDATE_INTERFACES_PCK_PW126 = FALSE\r\n"),
                      ("sem quebra no fim", b"[X]\nA=\xe7\xe3o"), ("vazio", b""),
                      ("UTF-16", b"\xff\xfe" + "[X]\r\nNOME=João\r\n".encode("utf-16-le")),
                      ("UTF-8 com BOM", b"\xef\xbb\xbf" + "[X]\r\nNOME=João\r\n".encode("utf-8"))):
        j = cena.jogo(config=cfg)
        cena.motor(j).aplicar()
        d = open(L.caminho(j), "rb").read()
        outras = lambda b: [x for x in L._decodificar(b)[2].splitlines() if "NO_UPDATE" not in x]
        lig = L.ligadas(d) and outras(d) == outras(cfg)
        cena.motor(j).desfazer()
        ok(lig and open(L.caminho(j), "rb").read() == cfg, f"config.ini {nome}: liga, preserva o resto e devolve")
    j = cena.jogo(config=CONFIG)
    cena.motor(j).aplicar()
    with open(L.caminho(j), "ab") as f:
        f.write(b"LAST_LOGIN=2\r\n")
    cena.motor(j).desfazer()
    ok(open(L.caminho(j), "rb").read() == CONFIG + b"LAST_LOGIN=2\r\n",
       "config.ini reescrito pelo launcher: só as duas chaves voltam")
    j = cena.jogo(config=CONFIG)
    cena.motor(j).aplicar()
    with open(L.caminho(j), "wb") as f:
        f.write(CONFIG + b"Z=1\r\n")
    cena.motor(j).aplicar()
    lig = L.ligadas(open(L.caminho(j), "rb").read())
    cena.motor(j).desfazer()
    ok(lig and open(L.caminho(j), "rb").read() == CONFIG + b"Z=1\r\n", "proteções apagadas pelo launcher: reparar religa")
    j = cena.jogo(config=None)
    r = cena.motor(j).aplicar()
    ok(r["ok"] and any("config.ini" in a for a in r["avisos"]) and not os.path.exists(L.caminho(j)),
       "sem config.ini: instala e orienta")


def t_tela(cena):
    print("6b) Ajuste do radar à tela (linha entre os blocos do mapa)")
    ok([R.na_tela(x, w, R.escala(2542, 991)) for x, w in ((307, 128), (253, 180), (199, 232))] == [165, 232, 300],
       "reproduz os tamanhos da prova no jogo")
    ok(R.fendas(165) == (1, 1) and R.fendas(232) == (0, 0) and R.fendas(327)[0] == 3, "reproduz as linhas da prova")
    telas = [(1024, 768), (1280, 720), (1280, 1024), (1366, 768), (1440, 900), (1600, 900), (1680, 1050), (1920, 1080),
             (1920, 1017), (2560, 1440), (2542, 991), (3440, 1440), (3840, 2160), (800, 600)]
    ruins = []
    for l, a in telas + [(l, int(l * 9 / 16) - 40) for l in range(1000, 2600, 7)]:
        e = R.escala(l, a)
        for x, y, w in ((307, 6, 128), (253, 8, 180), (199, 10, 232)):
            for p in (x, y):
                np, nw = R.ajustar_eixo(p, w, e)
                if any(R.fendas(R.na_tela(np, nw, e))) or abs(nw - w) > 3 or abs(np + nw / 2 - p - w / 2) > 0.5:
                    ruins.append((l, a, p, w, np, nw))
    ok(not ruins, f"sem linha em qualquer tela, mudando no máximo 3 px e 0,5 px no centro {ruins[:3]}")
    d = mapa_xml("v1")
    ok(R.ajustar_mapa(d, 1366, 768) == d, "sem escala a corrigir, o arquivo não muda")
    n = R.ajustar_mapa(mapa_xml("v1original"), 2542, 991)
    ok(n != mapa_xml("v1original") and n.decode("utf-16").count("Hide_2") == 1
       and 'Name="cover" x="1"' in n.decode("utf-16"), "só o radar muda")
    ok(R.tela_do_jogo(b"[Video]\r\nRenderWid = 1920\r\nRenderHei = 1080\r\nScaleUI = 1\r\n") == "1920x1080"
       and R.tela_do_jogo(b"RenderWid = 1920\nRenderHei = 1080\nScaleUI = 0\n") == "" and R.tela_do_jogo(b"") == "",
       "lê a tela e a escala do jogo")
    j = cena.jogo()
    os.makedirs(os.path.join(j, "userdata"))
    with open(os.path.join(j, "userdata", "SystemSettings.ini"), "wb") as f:
        f.write(b"[Video]\r\nRenderWid = 1920\r\nRenderHei = 1080\r\nFullScreen = 0\r\nScaleUI = 1\r\n")
    f0 = foto(j)
    cena.motor(j).aplicar({"minimapa": "grande"})
    s = cena.motor(j).situacao()
    ok(s["tela_do_jogo"] == "1920x1080" and s["tela_mudou"], "a situação avisa que a tela é outra")
    r = cena.motor(j).aplicar({"minimapa": "grande", "tela": "1920x1080"})
    ok(r["alterados"] == ["interfaces.pck"] and not cena.motor(j).situacao()["tela_mudou"]
       and entradas(os.path.join(j, "interfaces.pck"))["interfaces\\map.xml"] == R.ajustar_mapa(d, 1920, 1080),
       "ajustar a tela só muda o interfaces.pck")
    RS.gravar(j, 2560, 1440, False, lista=[])
    s = cena.motor(j).situacao()
    ok(s["tela_do_jogo"] == "2560x1440" and s["tela_mudou"], "trocar a resolução pelo Configurador pede o radar novo")
    cena.motor(j).aplicar({"minimapa": "grande", "tela": s["tela_do_jogo"]})
    ok(entradas(os.path.join(j, "interfaces.pck"))["interfaces\\map.xml"] == R.ajustar_mapa(d, 2560, 1440)
       and not cena.motor(j).situacao()["tela_mudou"], "radar refeito para a resolução nova")
    RS.voltar(j, lista=[])
    cena.motor(j).aplicar({"minimapa": "grande", "tela": "1366x768"})
    ok(entradas(os.path.join(j, "interfaces.pck")) == entradas(os.path.join(cena.dist, "v1", "interfaces.pck")),
       "sem o que ajustar, interfaces.pck = publicado, entrada por entrada")
    cena.motor(j).desfazer()
    ok(foto(j) == f0, "desfazer")
    ok(erro(lambda: cena.motor(j).aplicar({"tela": "gigante"})) == "opcao_invalida", "tela inválida é recusada")


def t_conversao(cena):
    print("6d) Estado antigo com o interfaces.pck inteiro vira camadas")
    publicado = open(os.path.join(cena.dist, "v1", "interfaces.pck"), "rb").read()
    original = M.Tema.contribuir

    def antigo(plano, opcoes, conteudo):  # o que as versões até a v1.2.0 faziam
        original(plano, opcoes, conteudo)
        plano.camadas.pop("interfaces.pck")
        plano.interfaces_extra.pop("interfaces\\map.xml", None)
        plano.inteiros["interfaces.pck"] = lambda: publicado

    def instalar_antigo(j, est):
        M.Tema.contribuir = staticmethod(antigo)
        try:
            N.Motor(j, cena.ct["v1"], est, processos=[]).aplicar({"minimapa": "grande"})
        finally:
            M.Tema.contribuir = original

    est = os.path.join(cena.raiz, "estado_conv")
    j = cena.jogo()
    f0 = foto(j)
    instalar_antigo(j, est)
    m = N.Motor(j, cena.ct["v1"], est, processos=[])
    rec = m.est.ler()["pacotes"]["interfaces.pck"]
    copia = os.path.join(m.est.originais, rec["original"]["copia"])
    ok(rec["tipo"] == "inteiro" and os.path.isfile(copia), "cena: estado antigo com o interfaces.pck inteiro")
    r = m.aplicar({"minimapa": "grande"})
    rec = N.Motor(j, cena.ct["v1"], est, processos=[]).est.ler()["pacotes"]["interfaces.pck"]
    ok("interfaces.pck" in r["alterados"] and rec["tipo"] == "camadas" and not os.path.isfile(copia)
       and igual_publicado(cena, j, pacotes=["interfaces.pck"]),
       "a aplicação nova volta ao original guardado, grava em camadas e apaga a cópia inteira")
    N.Motor(j, cena.ct["v1"], est, processos=[]).desfazer()
    ok(foto(j) == f0, "desfazer depois da conversão volta ao jogo de antes da primeira instalação")
    for ponto in ("guardado:interfaces.pck", "convertido:interfaces.pck", "camada:interfaces.pck:tema"):
        est2 = os.path.join(cena.raiz, "estado_conv_" + ponto.split(":")[0])
        shutil.rmtree(est2, ignore_errors=True)
        j = cena.jogo()
        instalar_antigo(j, est2)
        antes = foto(j)

        def gancho(p, alvo=ponto):
            if p == alvo:
                raise N.Interrupcao()
        try:
            N.Motor(j, cena.ct["v1"], est2, processos=[], gancho=gancho).aplicar({"minimapa": "grande"})
            ok(False, f"interrompe em {ponto}")
            continue
        except N.Interrupcao:
            pass
        m = N.Motor(j, cena.ct["v1"], est2, processos=[])
        ok(m.recuperar() == "revertida" and foto(j) == antes and m.est.ler()["pacotes"]["interfaces.pck"]["tipo"] == "inteiro",
           f"interrompida em {ponto}: volta ao estado antigo, byte a byte")


def t_base_compacto(cena):
    print("6c) Versão com o compacto nos pacotes (avulsos): grande e original viram variantes")
    v = "v1"
    d = os.path.join(cena.dist, v)
    mini = {t: {"map.xml": mapa_xml(v + t), "minimapdir.tga": dados("letras", v + t)} for t in ("original", "grande")}
    ct_dir = os.path.join(cena.raiz, "ct_base_compacto")
    G.gerar(d, cena.srv, ct_dir, versao=v, minimapas=mini, log=lambda *_: None, efeitos=efeitos())
    ct = CT.Conteudo(ct_dir)
    ok(ct.info["minimapa_base"] == "compacto" and set(ct.info["minimapas"]) == set(M.MINIMAPAS)
       and ct.opcoes["minimapa"]["padrao"] == "original", "base compacto; padrão continua o original")
    j = cena.jogo()
    f0 = foto(j)
    mot = lambda: N.Motor(j, ct, os.path.join(cena.raiz, "estado_bc"), processos=[])
    pub = entradas(os.path.join(d, "interfaces.pck"))
    pub_s = entradas(os.path.join(d, "surfaces.pck"))
    mot().aplicar({"minimapa": "compacto"})
    ok(entradas(os.path.join(j, "interfaces.pck")) == pub
       and entradas(os.path.join(j, "surfaces.pck")) == pub_s, "compacto = os pacotes publicados, sem camada de opção")
    for t in ("grande", "original"):
        mot().aplicar({"minimapa": t})
        a, b = entradas(os.path.join(j, "interfaces.pck")), entradas(os.path.join(j, "surfaces.pck"))
        ok(a["interfaces\\map.xml"] == mini[t]["map.xml"] and b["surfaces\\ingame\\minimapdir.tga"] == mini[t]["minimapdir.tga"]
           and {k: x for k, x in a.items() if k != "interfaces\\map.xml"} == {k: x for k, x in pub.items() if k != "interfaces\\map.xml"},
           f"{t}: só o map.xml e as letras mudam")
    mot().desfazer()
    ok(foto(j) == f0, "desfazer")
    tres = dict(mini, compacto={"map.xml": mapa_xml(v + "compacto"), "minimapdir.tga": dados("letras", v + "compacto")})
    try:
        G.gerar(d, cena.srv, os.path.join(cena.raiz, "ct_tres"), versao=v, minimapas=tres, log=lambda *_: None, efeitos=efeitos())
        recusou = False
    except SystemExit:
        recusou = True
    ok(recusou, "os três tamanhos de uma vez: recusa (um deles tem de ser o dos pacotes)")


def t_edicoes(cena):
    print("7) Módulos e edições")

    class Extra(M.Modulo):
        id = "segredo"
        edicao = "completa"
        proibido_na_publica = ("segredo.bin",)
    todos = M.TODOS
    M.TODOS = todos + (Extra,)
    try:
        ok("segredo" not in [m.id for m in M.da_edicao("publica")], "módulo extra fora da edição pública")
        ok([m.id for m in M.da_edicao("completa")][-1] == "segredo", "edição completa inclui os públicos e os extras")
        ok(MT.proibidos_na_publica()["segredo"] == ("segredo.bin",), "lista do proibido vem do módulo")
        marcas = os.path.join(cena.raiz, "marcas.json")
        with open(marcas, "w", encoding="utf-8") as f:
            json.dump({"recursos": {"recurso_x": {"arquivos": ["x_receita.json"], "marcas": ["marca_x"]}}}, f)
        ok(MT.proibidos_na_publica(marcas)["recurso_x"] == ("x_receita.json", "marca_x"), "marcas da pasta extras são lidas")
        ok("recurso_x" not in MT.proibidos_na_publica(os.path.join(cena.raiz, "nao_existe.json")),
           "sem a pasta extras: só as marcas dos módulos")
    finally:
        M.TODOS = todos
    proibidos = {"recurso_x": ("x_receita.json", "marca_x")}


    d = os.path.join(cena.raiz, "pacote")
    os.makedirs(os.path.join(d, "motor"))
    with open(os.path.join(d, "motor", "ok.py"), "wb") as f:
        f.write(b"print('tudo publico')")
    gravar_pck(os.path.join(d, "shaders.pck"), {"shaders\\a.txt": b"x" * 50})
    ok(MT.conteudo_proibido(d, proibidos) == [], "pacote limpo passa")
    gravar_pck(os.path.join(d, "shaders.pck"), {"shaders\\a.txt": b"x", "shaders\\matters\\marca_x\\a.ecm": b"y"})
    r = MT.conteudo_proibido(d, proibidos)
    ok(len(r) == 1 and "shaders.pck" in r[0] and "marca_x" in r[0], "entrada privada em pacote compartilhado é achada")
    os.remove(os.path.join(d, "shaders.pck"))
    with open(os.path.join(d, "motor", "x_receita.json"), "wb") as f:
        f.write(b"")
    with open(os.path.join(d, "motor", "x.json"), "wb") as f:
        f.write('"pasta": "shaders/matters/MARCA_X"'.encode("utf-16"))
    r = MT.conteudo_proibido(d, proibidos)
    ok(len(r) == 2, "arquivo extra e texto (mesmo em UTF-16) são achados")


def t_cli(cena):
    print("8) Linha de comando")
    j = cena.jogo()

    def cli(*a):
        r = subprocess.run([sys.executable, os.path.join(INST, "motor", "motor.py"), *a, "--conteudo",
                            cena.ct["v1"].pasta, "--estado", os.path.join(cena.raiz, "estado_cli")], capture_output=True)
        linhas = [json.loads(x) for x in r.stdout.decode("utf-8").splitlines()]
        return r.returncode, linhas
    rc, li = cli("info")
    ok(rc == 0 and li[-1]["opcoes"]["minimapa"]["valores"] == ["original", "compacto", "grande"], "info")
    rc, li = cli("aplicar", "--jogo", j, "--opcoes", '{"minimapa": "compacto"}')
    ok(rc == 0 and li[-1]["ok"] and any(x["tipo"] == "progresso" for x in li) and igual_publicado(cena, j, tam="compacto"),
       "aplicar com progresso e resultado em JSON")
    rc, li = cli("situacao", "--jogo", j)
    ok(li[-1]["opcoes"]["minimapa"] == "compacto" and li[-1]["trocados"] == [] and li[-1]["launcher"], "situação")
    rc, li = cli("reparar", "--jogo", j)
    ok(rc == 0 and li[-1]["alterados"] == [], "reparar sem nada a fazer")
    rc, li = cli("desfazer", "--jogo", j)
    ok(rc == 0 and sha(os.path.join(j, "gfx.pck")) == sha(os.path.join(cena.srv, "gfx.pck")), "desfazer")
    rc, li = cli("aplicar", "--jogo", os.path.join(cena.raiz, "vazia"))
    ok(rc == 1 and li[-1]["codigo"] == "pasta_errada" and li[-1]["mensagem"], "erro em JSON com código 1")


def main():
    raiz = tempfile.mkdtemp(prefix="yakuza_teste_")
    try:
        cena = Cena(raiz)
        for t in (t_camadas, t_instalar, t_efeitos, t_pre, t_servidor_novo, t_registro, t_interrupcao, t_launcher, t_tela, t_conversao, t_base_compacto, t_edicoes, t_cli):
            t(cena)
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    for f in falhas:
        print("  - " + f)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
