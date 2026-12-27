"""Testes das opções que mudam o elements.data, o shaders.pck e os arquivos soltos (anéis e bestas).

    python testar_opcoes.py            dados sintéticos, em pasta temporária
    python testar_opcoes.py --reais    também com cópias dos arquivos reais do servidor (cerca de 2,3 GB)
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
import testar_motor as TM  # noqa: E402
import camadas as C  # noqa: E402
import conteudo as CT  # noqa: E402
import dados_jogo as D  # noqa: E402
import estado as E  # noqa: E402
import gerar_conteudo as G  # noqa: E402
import launcher as L  # noqa: E402
import montar as MT  # noqa: E402
import nucleo as N  # noqa: E402
import projeto as PJ  # noqa: E402
import resolucao as RS  # noqa: E402

falhas = []
BESTAS = [14891, 14887, 14892]
OPC = {"minimapa": "grande", "tela": "", "gfx": ["todos"], "trees": True, "aneis": 0, "bestas": []}


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


# ---------------------------------------------------------------- dados sintéticos

def _str(b, off, v, n=128):
    v = v.encode("gbk")
    b[off:off + n] = v + b"\0" * (n - len(v))


def _wstr(b, off, v, n=64):
    v = v.encode("utf-16-le")
    b[off:off + n] = v + b"\0" * (n - len(v))


ARMAS = ((14891, "★Alma", "Models\\弩\\a.ecm"), (14887, "★Supernova", "Models\\弩\\b.ecm"), (14892, "★★Trovão", "Models\\弩\\c.ecm"),
         (14920, "★Roda", "Models\\弩\\roda.ecm"), (500, "Arco comum", "Models\\弓\\x.ecm"))
TORRES = ((10021, 35.0, 30.0, "models\\torres\\v1.ecm"), (57641, 35.0, 30.0, "models\\torres\\v1.ecm"),
          (10022, 47.0, 47.0, "models\\torres\\v2.ecm"))


def elements(outros=b"outros itens do servidor", alcance=None, nome_arma=None, origem=None, versao=0x30000091, desloca=0):
    d = bytearray(struct.pack("<II", versao, 7))
    d += struct.pack("<I", 0)                                   # complementos
    m = bytearray(68); struct.pack_into("<I", m, 0, 1); _wstr(m, 4, "Longo alcance")
    d += struct.pack("<I", 1) + m
    d += struct.pack("<I", 2)
    for i, n in ((209, "Besta"), (96, "Arco")):
        s = bytearray(356); struct.pack_into("<I", s, 0, i); _wstr(s, 4, n); d += s
    d += struct.pack("<I", len(ARMAS) + desloca)
    for k in range(desloca):                                    # armas novas do servidor, antes das outras
        a = bytearray(1424); struct.pack_into("<3I", a, 0, 900 + k, 1, 209); _wstr(a, 12, f"Nova {k}"); _str(a, 80, "Models\\弩\\n.ecm"); _str(a, 208, "0")
        d += a
    for i, n, mod in ARMAS:
        a = bytearray(1424)
        struct.pack_into("<3I", a, 0, i, 1, 209 if "弩" in mod else 96)
        _wstr(a, 12, nome_arma if nome_arma and i == 14891 else n)
        _str(a, 80, mod if "弩" in mod else "0"); _str(a, 208, "0" if "弩" in mod else mod); _str(a, 336, mod); _str(a, 464, "icone.dds")
        d += a
    prox = bytearray(200); struct.pack_into("<II", prox, 0, 3, 1); _wstr(prox, 8, "Armadura")
    d += prox + outros
    d += struct.pack("<I", 1)                                   # moda
    md = bytearray(736); struct.pack_into("<3I", md, 0, 62392, 1, 96); _wstr(md, 12, origem or "Arco: Andrômeda")
    _str(md, 108, "Models\\moda.ecm"); _str(md, 236, "i.dds"); _str(md, 412, "时装动作_弓", 32); _str(md, 444, "0"); _str(md, 572, "configs\\arco.ecm")
    d += md + b"\xff" * 800
    for i, at, ag, mod in TORRES:
        t = bytearray(1664); struct.pack_into("<I", t, 0, i); _str(t, 144, mod)
        struct.pack_into("<f", t, 668, (alcance or at) if i == 10022 else at); struct.pack_into("<f", t, 708, ag)
        d += t
    return bytes(d) + b"fim"


SKINS_PADRAO = {"skins_modo": "preset", "skins_avancadas": []}
VISUAL_PADRAO = {"fundo_equipe": "tinta", "fundo_inventario": "tinta", "fundo_personagem": "tinta",
                 "fundo_cla": "tinta", "grupo": "dragao", "status": "yakuza", "chi": "original"}


def visual_falso(pasta):
    """Pasta como a do codigo\\tema\\visual.py, com texturas sintéticas (bytes distintos por painel e estilo)."""
    caminhos = {"equipe_fundo": "surfaces\\0zig\\t\\t_fundo.tga", "inventario": "surfaces\\0zig\\bag\\b_background.tga",
                "personagem": "surfaces\\0zig\\c\\c_background.tga", "habilidades": "surfaces\\0zig\\e\\e_background.tga",
                "cla": "surfaces\\0zig\\g\\g_background.tga",
                "grupo_mascote": "surfaces\\0zig\\grupo\\layout_grupo.tga", "quadro_alvo": "surfaces\\0zig\\tg\\tg_2.tga",
                "icone_chi": ["surfaces\\0zig\\tg\\chi_on.tga", "surfaces\\0zig\\tg\\chi_off.tga"]}
    estilos_de = {"grupo_mascote": ("torii", "katanas", "nenhuma"), "quadro_alvo": ("original", "serpente"),
                  "icone_chi": ("chama", "sakura"), "habilidades": ("tinta", "sombra")}
    man = {"paineis": {}, "padrao": {"habilidades": "original"}}
    for painel, cams in caminhos.items():
        cams = cams if isinstance(cams, list) else [cams]
        item = {"caminhos": cams + (["interfaces\\teammain.xml"] if painel == "grupo_mascote" else []), "estilos": {}}
        for e in estilos_de.get(painel, ("original", "sombra")):
            arqs = {}
            for i, cam in enumerate(cams + (["interfaces\\teammain.xml"] if e == "nenhuma" else [])):
                dados = f"textura {painel} {e} {i}".encode() * 50
                rel = f"{painel}/{e}_{i}.tga"
                os.makedirs(os.path.join(pasta, painel), exist_ok=True)
                with open(os.path.join(pasta, rel), "wb") as f:
                    f.write(dados)
                arqs[cam] = {"arquivo": rel, "tamanho": len(dados), "sha256": hashlib.sha256(dados).hexdigest()}
            item["estilos"][e] = {"arquivos": arqs}
        man["paineis"][painel] = item
    E.gravar_json(os.path.join(pasta, "visual.json"), man)
    return pasta


def opcoes_falsas():
    skins = [{"alvo": i, "nome": n, "visual": "Arco: Andrômeda",
              "origem": {"id": 62392, "nome": "Arco: Andrômeda", "dir": "0", "esq": "configs\\arco.ecm", "chao": "Models\\moda.ecm"},
              "campos": [[80, "str", m, "0"], [208, "str", "0", "configs\\arco.ecm"], [336, "str", m, "Models\\moda.ecm"], [8, "u32", 209, 96]]}
             for i, n, m in ARMAS[:3]]
    torres = [{"id": i, "modelo": m, "novo": m.replace("models\\torres", "shaders\\npcs\\alcance_yakuza"), "ataque": a, "agressao": g}
              for i, a, g, m in TORRES]
    comum = {f"shaders\\npcs\\alcance_yakuza\\malha{i}.ski": hashlib.sha256(bytes([i])).digest() * 40 for i in range(6)}
    ents = {n: dict(comum, **{"shaders\\npcs\\alcance_yakuza\\v1.ecm": f"anel {n}".encode() * 30,
                              "shaders\\npcs\\alcance_yakuza\\v2.ecm": b"v2" * 30}) for n in (30, 35, 2)}
    s1 = {"gfx\\yakuza_alcance\\anel30.gfx": b"30", "gfx\\textures\\yakuza_alcance\\fino.tga": b"tga" * 500}
    return {"skins": skins, "torres": torres, "entradas": ents,
            "soltos": {30: s1, 35: {"gfx\\yakuza_alcance\\anel35.gfx": b"35", "gfx\\textures\\yakuza_alcance\\fino.tga": b"tga" * 500},
                       2: dict(s1, **{"gfx\\yakuza_alcance\\anel35.gfx": b"35"})}}


SHADERS = {f"shaders\\a{i}.txt": f"original {i}".encode() * 9 for i in range(120)}


class Cena(TM.Cena):
    """A cena do motor, com elements.data sintético, shaders.pck e as opções no conteúdo."""

    def __init__(self, raiz):
        super().__init__(raiz)
        with open(os.path.join(self.srv, "data", "elements.data"), "wb") as f:
            f.write(elements())
        TM.gravar_pck(os.path.join(self.srv, "shaders.pck"), SHADERS)
        os.makedirs(os.path.join(self.srv, "gfx", "textures"))      # pastas que o jogo já tem
        for v in ("v1", "v2"):
            mini = {t: {"map.xml": TM.mapa_xml(v + t), "minimapdir.tga": TM.dados("letras", v + t)} for t in ("compacto", "original")}
            d = os.path.join(raiz, "cto_" + v)
            G.gerar(os.path.join(self.dist, v), self.srv, d, versao=v, minimapas=mini, log=lambda *_: None, opcoes_jogo=opcoes_falsas(),
                    visual=visual_falso(os.path.join(raiz, "visual_" + v)))
            ok(TM.ligar_opcionais(d) == dict({"minimapa": "original", "tela": "", "gfx": [], "trees": False, "aneis": 0, "bestas": []},
                                             **VISUAL_PADRAO, **SKINS_PADRAO), "padrões de verdade: minimapa original, visual de hoje e tudo desligado")
            self.ct[v] = CT.Conteudo(d)

    def com_elements(self, dados):
        j = self.jogo()
        with open(os.path.join(j, "data", "elements.data"), "wb") as f:
            f.write(dados)
        return j


def foto(j):
    """Tudo o que há na pasta: sha e data de cada arquivo, e as pastas."""
    r = {}
    for raiz, ds, fs in os.walk(j):
        for d in ds:
            r[os.path.relpath(os.path.join(raiz, d), j) + "\\"] = None
        for n in fs:
            p = os.path.join(raiz, n)
            r[os.path.relpath(p, j)] = (E.sha_arquivo(p), os.stat(p).st_mtime_ns)
    c = L.caminho(j)
    r["config"] = E.sha_arquivo(c) if os.path.isfile(c) else None
    return r


def conteudos(f):
    return {k: (v[0] if isinstance(v, tuple) else v) for k, v in f.items()}


def ler(j, rel):
    with open(os.path.join(j, rel), "rb") as f:
        return f.read()


def arma(dados, i):
    a = D.SA.Elementos(dados=dados).arma_por_id[i]
    return a.dir, a.esq, a.chao, a.sub


def torre(dados, i):
    for rid, *_ in TORRES:
        pass
    p = dados.find(struct.pack("<I", i) + b"\0" * 140)
    return bytes(dados[p + 144:p + 272]).split(b"\0")[0].decode("gbk")


def erro(f):
    return TM.erro(f)


def t_opcoes(c):
    print("1) Anéis e bestas")
    j = c.jogo()
    f0, e0 = foto(j), ler(j, D.ARQUIVO)
    r = c.motor(j).aplicar()
    ok(r["opcoes"]["aneis"] == 0 and r["opcoes"]["bestas"] == [] and ler(j, D.ARQUIVO) == e0
       and foto(j)["shaders.pck"] == f0["shaders.pck"] and not os.path.exists(os.path.join(j, "gfx", "yakuza_alcance")),
       "padrão: nenhum anel, sem skins, e nenhum arquivo deles tocado")
    c.motor(j).aplicar(dict(OPC, bestas=BESTAS))
    e1 = ler(j, D.ARQUIVO)
    ok(all(arma(e1, i) == ("0", "configs\\arco.ecm", "Models\\moda.ecm", 96) for i in (14891, 14887, 14892)), "as três bestas mudam")
    ok(arma(e1, 14920) == arma(e0, 14920) and arma(e1, 500) == arma(e0, 500), "a Roda e as outras armas não mudam")
    ok(all(torre(e1, t[0]) == t[3] for t in TORRES), "só skins: torres originais")
    esperado = bytearray(e0)
    for off, b in D.faixas_das_skins(e0, opcoes_falsas()["skins"]):
        esperado[off:off + len(b)] = b
    ok(bytes(esperado) == e1 and len(e1) == len(e0), "fora dos campos, byte a byte igual")
    for ids in ([14887], [14892, 14891], [14892]):
        r = c.motor(j).aplicar(dict(OPC, bestas=ids))
        e = ler(j, D.ARQUIVO)
        ok(all((arma(e, i) == arma(e1 if i in ids else e0, i)) for i in BESTAS) and arma(e, 14920) == arma(e0, 14920)
           and r["opcoes"]["bestas"] == [i for i in BESTAS if i in ids], f"só {ids}: as outras bestas voltam ao jogo")
    for ruim in ([14920], [14891, 14891], True, ["14891"]):
        ok(erro(lambda: c.motor(j).aplicar(dict(OPC, bestas=ruim))) == "opcao_invalida", f"lista inválida: {ruim!r}")
    m = c.motor(j)
    for antigo, novo in ((True, BESTAS), (False, [])):
        st = m.est.ler()
        st["opcoes"]["bestas"] = antigo
        E.gravar_json(m.est.arq, st)
        ok(c.motor(j).aplicar()["opcoes"]["bestas"] == novo and ler(j, D.ARQUIVO) == (e1 if novo else e0), f"opção antiga {antigo}: {'todas' if novo else 'nenhuma'}")
    for n in (30, 35, 2):
        c.motor(j).aplicar(dict(OPC, bestas=BESTAS, aneis=n))
        e = ler(j, D.ARQUIVO)
        ok(all(torre(e, t[0]).startswith("shaders\\npcs\\alcance_yakuza") for t in TORRES) and arma(e, 14891) == arma(e1, 14891),
           f"{n} anel(is): torres apontam para os modelos novos e as skins continuam")
        ents = TM.entradas(os.path.join(j, "shaders.pck"))
        o = opcoes_falsas()
        ok(all(ents[k] == v for k, v in SHADERS.items()) and all(ents[k] == v for k, v in o["entradas"][n].items())
           and len(ents) == len(SHADERS) + len(o["entradas"][n]), f"{n}: shaders.pck = original + entradas dos anéis")
        ok(all(ler(j, k) == v for k, v in o["soltos"][n].items()) and os.path.exists(os.path.join(j, "gfx\\yakuza_alcance\\anel35.gfx")) == (n != 30)
           and os.path.exists(os.path.join(j, "gfx\\yakuza_alcance\\anel30.gfx")) == (n != 35),
           f"{n}: só os soltos dessa escolha")
    r = c.motor(j).aplicar(dict(OPC, bestas=BESTAS, aneis=30))
    ok(D.ARQUIVO not in r["alterados"] and "shaders.pck" in r["alterados"], "de 2 para 30: elements.data não muda, shaders.pck sim")
    m = c.motor(j)
    st = m.est.ler()
    st["opcoes"]["aneis"] = 1  # estado gravado quando "1 anel" era o de 30 m
    E.gravar_json(m.est.arq, st)
    ok(c.motor(j).situacao()["opcoes"]["aneis"] == 30 and c.motor(j).aplicar()["alterados"] == [],
       "estado antigo com 1 anel: lido como 30, sem regravar nada")
    c.motor(j).aplicar(dict(OPC, bestas=BESTAS))
    ok(ler(j, D.ARQUIVO) == e1 and foto(j)["shaders.pck"] == f0["shaders.pck"] and not os.path.exists(os.path.join(j, "gfx", "yakuza_alcance")),
       "desligar só os anéis: skins ficam, shaders.pck e soltos voltam, pastas criadas somem")
    c.motor(j).aplicar(dict(OPC, aneis=2))
    ok(arma(ler(j, D.ARQUIVO), 14891) == arma(e0, 14891), "desligar só as skins: bestas voltam")
    r = c.motor(j).aplicar(dict(OPC, aneis=2))
    ok(r["alterados"] == [], "aplicar de novo não regrava nada")
    c.motor(j).desfazer()
    ok(foto(j) == f0, "desfazer devolve tudo byte a byte, com datas, sem pasta sobrando")
    ok(not os.listdir(c.motor(j).est.originais), "sem cópias de segurança sobrando")


def t_visual(c):
    print("1b) Fundos dos painéis e imagem do grupo")
    j = c.jogo()
    f0 = foto(j)
    c.motor(j).aplicar(dict(OPC))
    s0 = ler(j, "surfaces.pck")
    ents0 = TM.entradas(os.path.join(j, "surfaces.pck"))
    ok(not any("0zig" in k for k in ents0), "padrão: nenhuma textura de estilo no surfaces.pck")
    man = c.ct["v1"].json("visual/visual.json")
    assert "habilidades" not in man["paineis"] and "habilidades" not in man["padrao"]
    migradas = c.ct["v1"].opcoes_guardadas({"fundo_habilidades": "sombra", "fundo_cla": "tinta"})
    assert "fundo_habilidades" not in migradas and migradas["fundo_cla"] == "tinta"
    for opcao, painel, estilo in (("fundo_inventario", "inventario", "original"), ("fundo_personagem", "personagem", "sombra"),
                                  ("fundo_cla", "cla", "original"),
                                  ("grupo", "grupo_mascote", "nenhuma"), ("grupo", "grupo_mascote", "torii"),
                                  ("status", "quadro_alvo", "original"), ("chi", "icone_chi", "sakura")):
        r = c.motor(j).aplicar(dict(OPC, **{opcao: estilo}))
        ents = TM.entradas(os.path.join(j, "surfaces.pck"))
        arqs = man["paineis"][painel]["estilos"][estilo]["arquivos"]
        sup = {k.lower(): a for k, a in arqs.items() if k.lower().startswith("surfaces")}
        xml = {k.lower(): a for k, a in arqs.items() if k.lower().startswith("interfaces")}
        novas = {k for k in ents if k not in ents0 or ents[k] != ents0[k]}
        ents_if = TM.entradas(os.path.join(j, "interfaces.pck"))
        ok(set(r["alterados"]) - {"interfaces.pck"} == {"surfaces.pck"} and (not xml or "interfaces.pck" in r["alterados"]) and novas == set(sup)
           and all(ents[k] == c.ct["v1"].ler("visual/" + a["arquivo"]) for k, a in sup.items())
           and all(ents_if[k] == c.ct["v1"].ler("visual/" + a["arquivo"]) for k, a in xml.items()),
           f"{opcao} = {estilo}: só os arquivos dessa escolha, com os bytes do estilo")
    r = c.motor(j).aplicar(dict(OPC, fundo_equipe="sombra", fundo_personagem="original", grupo="katanas"))
    ents = TM.entradas(os.path.join(j, "surfaces.pck"))
    ok(len({k for k in ents if k not in ents0}) == 3 and r["opcoes"]["fundo_equipe"] == "sombra", "três escolhas juntas")
    for ruim in ({"grupo": "lanterna"}, {"fundo_equipe": "clean"}, {"fundo_inventario": True}, {"chi": "tomoe"}):
        ok(erro(lambda ruim=ruim: c.motor(j).aplicar(dict(OPC, **ruim))) == "opcao_invalida", f"valor inválido: {ruim}")
    c.motor(j).aplicar(dict(OPC))
    ok(ler(j, "surfaces.pck") == s0, "de volta ao padrão: surfaces.pck byte a byte o de antes")
    c.motor(j).desfazer()
    ok(foto(j) == f0, "desfazer devolve tudo")
    vazio = visual_falso(os.path.join(c.raiz, "visual_incompleto"))
    os.remove(os.path.join(vazio, "grupo_mascote", "katanas_0.tga"))
    m = E.ler_json(os.path.join(vazio, "visual.json"))
    del m["paineis"]["grupo_mascote"]["estilos"]["katanas"]
    E.gravar_json(os.path.join(vazio, "visual.json"), m)
    try:
        G._copiar_visual(vazio, os.path.join(c.raiz, "visual_saida"), lambda *_: None)
        abortou = False
    except SystemExit as ex:
        abortou = "grupo_mascote/katanas" in str(ex)
    ok(abortou, "montagem aborta se faltar a textura de um estilo oferecido")


def t_ordens(c):
    print("2) Ligar e desligar em todas as ordens")
    estados = [(0, []), (0, BESTAS), (30, []), (35, BESTAS[:1]), (2, []), (2, BESTAS[1:])]
    ref = {}
    for a, b in estados:
        j = c.jogo()
        c.motor(j).aplicar(dict(OPC, aneis=a, bestas=b))
        ref[(a, tuple(b))] = conteudos(foto(j))
    j = c.jogo()
    f0 = foto(j)
    ruins = []
    for x in estados:
        for y in estados:
            c.motor(j).aplicar(dict(OPC, aneis=x[0], bestas=x[1]))
            c.motor(j).aplicar(dict(OPC, aneis=y[0], bestas=y[1]))
            if conteudos(foto(j)) != ref[(y[0], tuple(y[1]))]:
                ruins.append((x, y))
    c.motor(j).desfazer()
    ok(not ruins and foto(j) == f0, f"36 trocas chegam ao mesmo resultado da instalação direta, e desfazer volta {ruins[:3]}")


def t_servidor(c):
    print("3) elements.data diferente do da montagem")
    j = c.com_elements(elements(outros=b"itens novos do servidor, com outro tamanho" * 50, desloca=3))
    f0 = foto(j)
    c.motor(j).aplicar(dict(OPC, aneis=2, bestas=BESTAS))
    e = ler(j, D.ARQUIVO)
    ok(arma(e, 14891)[1] == "configs\\arco.ecm" and torre(e, 10022).startswith("shaders") and b"itens novos do servidor" in e
       and 900 in D.SA.Elementos(dados=e).arma_por_id, "servidor mudou outros itens: aplica e mantém o que é novo")
    c.motor(j).desfazer()
    ok(foto(j) == f0, "e desfaz")
    for nome, dados, opc, texto in (
            ("alcance de torre", elements(alcance=50.0), dict(OPC, aneis=30), "os anéis das torres"),
            ("nome da arma", elements(nome_arma="★Outra"), dict(OPC, bestas=BESTAS), "as skins das bestas"),
            ("visual de origem", elements(origem="Arco: Outro"), dict(OPC, bestas=BESTAS), "as skins das bestas"),
            ("formato do arquivo", elements()[:8] + struct.pack("<I", 9999999) + elements()[12:], dict(OPC, bestas=BESTAS), "as skins")):
        j = c.com_elements(dados)
        f0 = foto(j)
        try:
            c.motor(j).aplicar(opc)
            ok(False, nome)
        except N.ErroMotor as ex:
            ok(ex.codigo == "opcao_incompativel" and texto in ex.mensagem and "Desligue" in ex.mensagem and foto(j) == f0,
               f"{nome} mudou: nada é alterado, e a mensagem diz o que desligar")
        c.motor(j).aplicar(OPC)
        ok(ler(j, D.ARQUIVO) == dados, f"{nome}: o resto instala com a opção desligada")
    d = bytearray(elements())
    for off, b in D.faixas_das_skins(bytes(d), opcoes_falsas()["skins"])[:4]:
        d[off:off + len(b)] = b
    j = c.com_elements(bytes(d))
    f0 = foto(j)
    c.motor(j).aplicar(dict(OPC, bestas=BESTAS))
    ok(arma(ler(j, D.ARQUIVO), 14892)[1] == "configs\\arco.ecm", "uma skin já aplicada à mão: segue sem erro")
    c.motor(j).desfazer()
    ok(foto(j) == f0, "e desfazer mantém a que já estava")
    o = opcoes_falsas()
    d = bytearray(elements(outros=b"MUDANCA PRIVADA DO JOGADOR"))
    for off, b in D.faixas_das_skins(bytes(d), o["skins"]) + D.faixas_das_torres(bytes(d), o["torres"]):
        d[off:off + len(b)] = b
    j = c.com_elements(bytes(d))
    TM.gravar_pck(os.path.join(j, "shaders.pck"), dict(SHADERS, **o["entradas"][2], **{"shaders\\matters\\outra_coisa\\x.ecm": b"outro_conteudo"}))
    for rel, b in o["soltos"][2].items():
        os.makedirs(os.path.dirname(os.path.join(j, rel)), exist_ok=True)
        with open(os.path.join(j, rel), "wb") as f:
            f.write(b)
    f0 = foto(j)
    c.motor(j).aplicar(dict(OPC, aneis=2, bestas=BESTAS))
    ok(TM.entradas(os.path.join(j, "shaders.pck"))["shaders\\matters\\outra_coisa\\x.ecm"] == b"outro_conteudo"
       and b"MUDANCA PRIVADA" in ler(j, D.ARQUIVO), "instalação completa à mão: aceita e preserva o que não é nosso")
    c.motor(j).desfazer()
    ok(foto(j) == f0, "e desfazer mantém os anéis e as skins postos à mão")
    c.motor(j).aplicar(OPC)
    f1 = foto(j)
    ok(f1[D.ARQUIVO] == f0[D.ARQUIVO] and f1["shaders.pck"] == f0["shaders.pck"], "com as opções desligadas, não remove o que não instalou")
    d = bytearray(elements())
    p = D.SA.Elementos(dados=bytes(d)).arma_por_id[14891].off + 208
    _str(d, p, "configs\\outro_visual.ecm")
    j = c.com_elements(bytes(d))
    ok(erro(lambda: c.motor(j).aplicar(dict(OPC, bestas=BESTAS))) == "opcao_incompativel", "arma com outro visual posto à mão: não passa por cima")
    ok(c.motor(j).aplicar(dict(OPC, bestas=[14887, 14892]))["ok"], "e ela desligada não impede as outras")


def t_launcher(c):
    print("4) Launcher, reparar e versão")
    j = c.jogo()
    c.motor(j).aplicar(dict(OPC, aneis=2, bestas=BESTAS))
    bom = conteudos(foto(j))
    for rel in ("shaders.pck", D.ARQUIVO):
        shutil.copyfile(os.path.join(c.srv, rel), os.path.join(j, rel))
        ok(c.motor(j).situacao()["trocados"] == [rel], f"{rel} reposto: o painel avisa")
        r = c.motor(j).aplicar()
        ok(r["alterados"] == [rel] and conteudos(foto(j)) == bom, f"{rel}: reparar só refaz ele")
    os.remove(os.path.join(j, "gfx\\yakuza_alcance\\anel35.gfx"))
    ok(c.motor(j).situacao()["trocados"] == ["gfx\\yakuza_alcance\\anel35.gfx"], "solto apagado: o painel avisa")
    c.motor(j).aplicar()
    ok(conteudos(foto(j)) == bom, "reparar repõe o solto")
    novo = elements(outros=b"atualizacao do servidor" * 9)
    with open(os.path.join(j, D.ARQUIVO), "wb") as f:
        f.write(novo)
    c.motor(j).aplicar()
    ok(arma(ler(j, D.ARQUIVO), 14887)[1] == "configs\\arco.ecm" and b"atualizacao do servidor" in ler(j, D.ARQUIVO), "elements.data novo: reparar aplica sobre ele")
    c.motor(j).desfazer()
    ok(ler(j, D.ARQUIVO) == novo and E.sha_arquivo(os.path.join(j, "shaders.pck")) == E.sha_arquivo(os.path.join(c.srv, "shaders.pck")),
       "e desfazer volta ao elements.data novo")
    j = c.jogo()
    c.motor(j).aplicar(dict(OPC, aneis=30, bestas=BESTAS))
    shutil.copyfile(os.path.join(c.srv, D.ARQUIVO), os.path.join(j, D.ARQUIVO))
    antes = foto(j)[D.ARQUIVO]
    r = c.motor(j).desfazer()
    ok(foto(j)[D.ARQUIVO] == antes and r["nao_alterados"] == [D.ARQUIVO], "desfazer não mexe no que o launcher trocou")
    j = c.jogo()
    c.motor(j).aplicar(dict(OPC, aneis=2, bestas=BESTAS))
    ok(c.motor(j).situacao()["desatualizado"] is False, "mesmo conteúdo: nada a atualizar")
    s = c.motor(j, "v2").situacao()
    ok(s["desatualizado"], "versão diferente: oferece atualizar")
    c.ct["v1"].info["id"] = "outro"
    ok(c.motor(j).situacao()["desatualizado"], "mesma versão com outro conteúdo: oferece atualizar")
    c.motor(j).aplicar()
    ok(not c.motor(j).situacao()["desatualizado"], "atualizado")
    c.ct["v1"] = CT.Conteudo(c.ct["v1"].pasta)
    r = c.motor(j, "v2").aplicar()
    ok(r["opcoes"]["aneis"] == 2 and r["opcoes"]["bestas"] == BESTAS, "versão nova mantém as opções")
    # estado gravado pelo programa anterior, sem as opções novas
    j = c.jogo()
    f0 = foto(j)
    c.motor(j).aplicar(OPC)
    m = c.motor(j)
    st = m.est.ler()
    for k in ("aneis", "bestas") + tuple(VISUAL_PADRAO) + tuple(SKINS_PADRAO):
        st["opcoes"].pop(k)
    st.pop("conteudo_id"), st.pop("pastas")
    E.gravar_json(m.est.arq, st)
    s = c.motor(j).situacao()
    r = c.motor(j).aplicar()
    ok(s["desatualizado"] and r["opcoes"] == dict(OPC, **VISUAL_PADRAO, **SKINS_PADRAO) and r["alterados"] == [], "estado do programa anterior: aceito, com os padrões novos")
    c.motor(j).desfazer()
    ok(foto(j) == f0, "e desfaz")


def t_pre(c):
    print("5) Pré-condições")
    j = c.jogo()
    os.remove(os.path.join(j, "shaders.pck"))
    ok(erro(lambda: c.motor(j).aplicar(dict(OPC, aneis=30))) == "arquivo_ausente", "sem shaders.pck: recusa só com os anéis")
    ok(c.motor(j).aplicar(dict(OPC, bestas=BESTAS))["ok"], "sem shaders.pck: as skins instalam")
    j = c.jogo()
    ents = dict(SHADERS)
    for k in list(ents)[:40]:
        ents[k] = ents[k] + b"outro"
    TM.gravar_pck(os.path.join(j, "shaders.pck"), ents)
    ok(erro(lambda: c.motor(j).aplicar(dict(OPC, aneis=30))) == "base_estranha", "shaders.pck de outra origem: recusa")
    ok(c.motor(j).aplicar(OPC)["ok"], "e o resto instala sem os anéis")
    j = c.jogo()
    os.link(os.path.join(j, D.ARQUIVO), os.path.join(c.raiz, "v.data"))
    ok(erro(lambda: c.motor(j).aplicar(dict(OPC, bestas=BESTAS))) == "arquivo_vinculado", "elements.data com hardlink: recusa")
    for ruim in (3, -1, "1", True, None, 1, "30"):
        ok(erro(lambda: c.motor(j).aplicar(dict(OPC, aneis=ruim))) == "opcao_invalida", f"anéis = {ruim!r}: recusa")


def t_interrupcao(c):
    print("6) Interrupções")

    def rodar(nome, preparar, operar):
        pontos = []
        j = c.jogo()
        preparar(j)
        operar(j, pontos.append)
        fim = conteudos(foto(j))
        ruins, n = [], 0
        for i, p in enumerate(pontos):
            if p.startswith("dados:") and i % 9:
                continue
            j = c.jogo()
            preparar(j)
            f0 = foto(j)
            cont = [0]

            def g(_p):
                cont[0] += 1
                if cont[0] - 1 == i:
                    raise N.Interrupcao()
            try:
                operar(j, g)
                ruins.append((i, "não parou"))
                continue
            except N.Interrupcao:
                pass
            n += 1
            m = c.motor(j)
            if m.recuperar() != "revertida" or foto(j) != f0 or m.avisos:
                dif = [k for k in set(f0) | set(foto(j)) if f0.get(k) != foto(j).get(k)]
                ruins.append((p, "não voltou", dif[:3], m.avisos))
                continue
            operar(j, lambda _p: None)
            if conteudos(foto(j)) != fim:
                ruins.append((p, "repetição diferente"))
            shutil.rmtree(os.path.dirname(j), ignore_errors=True)
        ok(not ruins and n > 8, f"{nome}: {n} pontos, tudo volta junto e pode repetir {ruins[:2]}")

    def ap(**k):
        return lambda j, g=lambda p: None: c.motor(j, gancho=g).aplicar(dict(OPC, **k))
    rodar("instalar com tudo", lambda j: None, ap(aneis=2, bestas=BESTAS))
    rodar("de 2 para 1 anel", ap(aneis=2, bestas=BESTAS), ap(aneis=30, bestas=BESTAS))
    rodar("desligar os anéis", ap(aneis=2, bestas=BESTAS), ap(bestas=BESTAS))
    rodar("desfazer", ap(aneis=2, bestas=BESTAS), lambda j, g: c.motor(j, gancho=g).desfazer())
    for ponto in ("antes:" + D.ARQUIVO, "guardado:shaders.pck", "antes:gfx\\yakuza_alcance\\anel35.gfx", "antes:confirmar"):
        j = c.jogo()
        f0 = foto(j)

        def q(p):
            if p == ponto:
                raise OSError("disco com defeito")
        ok(erro(lambda: c.motor(j, gancho=q).aplicar(dict(OPC, aneis=2, bestas=BESTAS))) == "falha" and foto(j) == f0, f"falha em {ponto}: tudo volta na hora")


def t_montagem(c):
    print("7) O que vai para o jogador")
    d = c.ct["v1"].pasta
    ok(MT.conferir_receitas(d) == [], "receitas enxutas passam")
    p = os.path.join(d, "bestas", "receita.json")
    b = open(p, "rb").read()
    for nome, troca in (("Roda", (b"14891", b"14920")), ("Cajado", (b"14887", b"14922")), ("nota", (b'"visual"', b'"nota":"x","visual"'))):
        with open(p, "wb") as f:
            f.write(b.replace(*troca, 1))
        ok(MT.conferir_receitas(d) != [], f"{nome} na receita: a montagem recusa")
    with open(p, "wb") as f:
        f.write(b)
    import torres as TR
    ok((D.M_ID, D.M_MODELO, D.M_ATAQUE, D.M_AGRESSAO) == (TR.M_ID, TR.M_MODELO, TR.M_ATAQUE, TR.M_AGRESSAO), "posições iguais às do torres.py")


def t_reais():
    print("8) Arquivos reais do servidor")
    import copy
    import skins_armas as SA
    import torres as TR
    from testar_pacotes_reais import resumo
    raiz = tempfile.mkdtemp(prefix="yakuza_op_")
    try:
        j = os.path.join(raiz, "The Classic PW 1.2.6")
        for n in N.PACOTES + ("ElementClient.exe", "shaders.pck", D.ARQUIVO):
            os.makedirs(os.path.dirname(os.path.join(j, n)), exist_ok=True)
            shutil.copy2(os.path.join(G.SERVIDOR, n), os.path.join(j, n))
        ct = CT.Conteudo(os.path.join(TM.PJ.SAIDA_INSTALADOR, "conteudo"))
        OPC = ct.opcoes_padrao()
        mot = lambda: N.Motor(j, ct, os.path.join(raiz, "estado"), processos=[])
        f0, base = foto(j), ler(j, D.ARQUIVO)
        so_srv = resumo(os.path.join(j, "shaders.pck"))
        mot().aplicar(dict(OPC, bestas=BESTAS))
        pub = os.path.join(TM.PJ.DIST_PUBLICA, "v1.1.0", "elements.data")
        ok(E.sha_arquivo(os.path.join(j, D.ARQUIVO)) == E.sha_arquivo(pub), "três bestas = elements.data público da v1.1.0, byte a byte")
        for n in (2, 35, 30):
            r = copy.deepcopy(TR.ler_receita())
            for m in r["modelos"]:
                if len(m["raios"]) == 2:
                    m["raios"] = m["raios"][G.ESCOLHAS_ANEIS[n]]
            plano = TR.planejar(base, G.SERVIDOR, r)
            d = bytearray(open(pub, "rb").read())
            TR.aplicar(d, plano)
            mot().aplicar(dict(OPC, bestas=BESTAS, aneis=n))
            ok(ler(j, D.ARQUIVO) == bytes(d), f"{n}: elements.data = gerado pelo tema sem recurso extra, byte a byte")
            esp = dict(so_srv, **{k.lower(): hashlib.sha1(v).hexdigest() for k, v in plano.entradas_apoio.items()})
            ok(resumo(os.path.join(j, "shaders.pck")) == esp, f"{n}: shaders.pck = servidor + {len(plano.entradas_apoio)} entradas dos anéis")
            ok({k: ler(j, k) for k in plano.soltos} == plano.soltos
               and sum(len(fs) for _r, _d, fs in os.walk(os.path.join(j, "gfx"))) == len(plano.soltos), f"{n}: {len(plano.soltos)} soltos iguais aos do tema")
        priv = os.path.join(TM.PJ.DIST_EXTRAS, "v1.1.0")
        mot().aplicar(dict(OPC, aneis=2, bestas=BESTAS))
        a, b = resumo(os.path.join(priv, "shaders.pck")), resumo(os.path.join(j, "shaders.pck"))
        ok(all(a[k] == v for k, v in b.items()) and all("alcance_yakuza" not in k for k in set(a) - set(b)),
           "comparado à distribuição com extras: igual; o que fica de fora não é dos anéis (recurso extra, entregue por extensão)")
        sol = os.path.join(priv, "soltos")
        ok(all(open(os.path.join(x, f), "rb").read() == ler(j, os.path.relpath(os.path.join(x, f), sol)) for x, _d, fs in os.walk(sol) for f in fs),
           "soltos iguais aos da privada aprovada")
        mot().desfazer()
        ok(foto(j) == f0, "desfazer byte a byte, com datas e sem pastas sobrando")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)


def t_reparar_e_desfazer(c):
    print("Reparar confere o conteúdo; Desfazer tudo volta ao que era antes do Configurador")
    op = {"minimapa": "grande", "trees": True, "aneis": 2, "bestas": BESTAS, "grupo": "katanas"}
    pacotes = ("surfaces.pck", "interfaces.pck", "gfx.pck", "trees.pck", "shaders.pck")
    solto = "gfx\\textures\\yakuza_alcance\\fino.tga"

    def estragar(j, pacote, nome):
        with open(os.path.join(j, pacote), "r+b") as f:
            t = C.Tabela(f)
            pos = t.campos(t.entradas[t.indice[nome]])[0] + 20
            f.seek(pos)
            b = f.read(8)
            f.seek(pos)
            f.write(bytes(255 - x for x in b))

    def cauda(j, pacote, n):
        """n > 0: sobra no fim; n < 0: falta no fim."""
        p = os.path.join(j, pacote)
        with open(p, "r+b") as f:
            f.seek(0, 2)
            f.write(b"\1" * n) if n > 0 else f.truncate(f.tell() + n)

    def sem_marca(j):
        est = c.motor(j).est
        d = est.ler()
        for r in d["pacotes"].values():
            if r["tipo"] == "camadas":
                r["original"].pop("marca", None)
        E.gravar_json(est.arq, d)

    def registro_antigo_e_sobra(j):
        sem_marca(j)
        cauda(j, "interfaces.pck", 4)

    def alterar_solto(j):
        with open(os.path.join(j, solto), "ab") as f:
            f.write(b"x")
    casos = [
        ("dado trocado no meio do surfaces.pck", lambda j: estragar(j, "surfaces.pck", "surfaces\\pasta\\arq005.dat"), ["surfaces.pck"]),
        ("dado trocado no shaders.pck", lambda j: estragar(j, "shaders.pck", sorted(entradas_da_camada(c, j, "shaders.pck"))[0]), ["shaders.pck"]),
        ("sobra no fim do interfaces.pck", lambda j: cauda(j, "interfaces.pck", 4), ["interfaces.pck"]),
        ("falta no fim do trees.pck", lambda j: cauda(j, "trees.pck", -50), ["trees.pck"]),
        ("sobra no fim, registro da v1.3.0", registro_antigo_e_sobra, ["interfaces.pck"]),
        ("arquivo dos anéis alterado", alterar_solto, [solto]),
        ("arquivo dos anéis apagado", lambda j: os.remove(os.path.join(j, solto)), [solto])]
    for nome, dano, alt in casos:
        j = c.jogo()
        f0 = foto(j)
        c.motor(j).aplicar(op)
        bom = conteudos(foto(j))
        dano(j)
        r = c.motor(j).aplicar(reparar=True)
        ok(r["alterados"] == alt and conteudos(foto(j)) == bom, f"{nome}: Reparar refaz só ele")
        r = c.motor(j).desfazer()
        ok(foto(j) == f0 and not r["nao_alterados"], f"{nome}: depois, Desfazer volta byte a byte")
        if alt[0].endswith(".pck"):
            c.motor(j).aplicar(op)
            dano(j)
            c.motor(j).desfazer()
            ok(foto(j) == f0, f"{nome}: Desfazer direto, sem reparar, também volta")
    j = c.jogo()
    c.motor(j).aplicar(op)
    f1 = foto(j)
    ok(c.motor(j).aplicar(reparar=True)["alterados"] == [] and foto(j) == f1, "nada danificado: Reparar não regrava nada")
    # arquivo dos anéis que já existia antes: é ele que volta, não o alterado depois
    j = c.jogo()
    os.makedirs(os.path.dirname(os.path.join(j, solto)))
    with open(os.path.join(j, solto), "wb") as f:
        f.write(b"de antes")
    f0 = conteudos(foto(j))
    c.motor(j).aplicar(op)
    alterar_solto(j)
    c.motor(j).aplicar(reparar=True)
    c.motor(j).desfazer()
    ok(conteudos(foto(j)) == f0, "arquivo dos anéis que já existia volta ao de antes do Configurador")
    # pacote que abre, mas é outro (o launcher atualizou): a parte dele fica
    j = c.jogo()
    c.motor(j).aplicar(op)
    C.acrescentar(os.path.join(j, "trees.pck"), CT.camada_de_arquivos("srv", {"trees\\do_servidor.dat": b"novo" * 50}).itens)
    c.motor(j).aplicar(reparar=True)
    c.motor(j).desfazer()
    ok("trees\\do_servidor.dat" in TM.entradas(os.path.join(j, "trees.pck")), "pacote atualizado pelo launcher: a atualização não é descartada")
    ok(all(TM.pck.Pck(os.path.join(j, n)).close() is None for n in pacotes), "todos os pacotes abrem no fim")


def entradas_da_camada(c, j, pacote):
    """Nomes que a instalação trocou ou acrescentou no pacote."""
    a, b = TM.entradas(os.path.join(c.srv, pacote)), TM.entradas(os.path.join(j, pacote))
    return [n for n in b if a.get(n) != b[n]]


def t_desfazer_resolucao(c):
    print("Desfazer tudo devolve a resolução trocada pelo Configurador")
    ini0 = b"[Video]\r\nRenderWid = 1920\r\nRenderHei = 1080\r\nFullScreen = 0\r\nScaleUI = 0\r\n[Audio]\r\nSoundVol = 3\r\n"

    def cena(protegido=False):
        j = c.jogo(config=TM.CONFIG + b"NO_UPDATE_INTERFACES_PCK_PW126=true\r\nNO_UPDATE_SURFACES_PCK_PW126=true\r\n") if protegido else c.jogo()
        os.makedirs(os.path.join(j, "userdata"))
        with open(RS.caminho(j), "wb") as f:
            f.write(ini0)
        f0 = conteudos(foto(j))
        c.motor(j).aplicar({"minimapa": "grande"})
        return j, f0

    def trocar(j, l, a, cheia=False, escala=None):
        antes = RS.valores(j)
        RS.gravar(j, l, a, cheia, lista=[], escala=escala)
        RS.anotar(c.motor(j).est, antes, RS.valores(j))
    j, f0 = cena()
    trocar(j, 1280, 720, True, True)
    trocar(j, 1600, 900)
    c.motor(j).aplicar({"minimapa": "compacto"})
    r = c.motor(j).desfazer()
    ok(conteudos(foto(j)) == f0 and not r["avisos"], "duas trocas: volta à de antes da primeira, sem deixar a cópia .yakuza")
    ok(not os.listdir(c.motor(j).est.originais), "nem o registro")
    j, f0 = cena()
    trocar(j, 1280, 720)
    with open(RS.caminho(j), "wb") as f:
        f.write(ini0.replace(b"1920", b"2560").replace(b"SoundVol = 3", b"SoundVol = 9"))
    antes = ler(j, "userdata\\SystemSettings.ini")
    r = c.motor(j).desfazer()
    ok(ler(j, "userdata\\SystemSettings.ini") == antes and RS.MUDOU_DEPOIS in r["avisos"], "mudada depois no jogo: fica a do jogador, com aviso")
    j, f0 = cena()
    trocar(j, 1280, 720)
    with open(RS.caminho(j), "ab") as f:
        f.write(b"Extra = 1\r\n")
    c.motor(j).desfazer()
    ok(ler(j, "userdata\\SystemSettings.ini") == ini0 + b"Extra = 1\r\n", "o resto do arquivo fica como o jogo deixou")
    j, f0 = cena()
    trocar(j, 1280, 720)
    os.remove(RS.caminho(j))
    r = c.motor(j).desfazer()
    ok(r["ok"] and any("resolução" in a for a in r["avisos"]) and not c.motor(j).est.ler(), "sem o arquivo do jogo: desfaz o resto e avisa")
    j, f0 = cena()
    trocar(j, 1280, 720)
    trocar(j, 1920, 1080)
    ok(not RS.tem_registro(c.motor(j).est), "voltou ao que era: nada a desfazer")
    # interrompido depois de gravar a resolução: tudo volta, e a repetição termina
    j, f0 = cena()
    trocar(j, 1280, 720)
    meio = foto(j)

    def para(p):
        if p == "antes:confirmar":
            raise N.Interrupcao()
    try:
        c.motor(j, gancho=para).desfazer()
    except N.Interrupcao:
        pass
    m = c.motor(j)
    ok(m.recuperar() == "revertida" and foto(j) == meio and RS.tem_registro(m.est), "interrompido: volta ao estado de antes de desfazer")
    m.desfazer()
    ok(conteudos(foto(j)) == f0, "e desfazer de novo termina")
    j, f0 = cena(protegido=True)
    r = c.motor(j).desfazer()
    ok(L.CONTINUAM in r["avisos"] and conteudos(foto(j)) == f0, "proteções ligadas antes: continuam, com a explicação")
    # pela linha de comando, como o Configurador faz
    j, f0 = cena()
    est = os.path.join(c.raiz, "estado")

    def cli(*a):
        r = subprocess.run([sys.executable, os.path.join(PJ.MOTOR, "motor.py"), *a, "--jogo", j, "--conteudo", c.ct["v1"].pasta,
                            "--estado", est], capture_output=True)
        return json.loads(r.stdout.decode("utf-8").splitlines()[-1])
    ok(cli("gravar-resolucao", "--largura", "1280", "--altura", "720", "--tela-cheia", "0")["ok"] and RS.tem_registro(c.motor(j).est),
       "gravar-resolucao anota o que havia")
    r = cli("reparar", "--opcoes", '{"minimapa": "original"}')
    ok(r["ok"] and r["opcoes"]["minimapa"] == "original", "reparar aceita as opções da tela")
    ok(cli("desfazer")["ok"] and conteudos(foto(j)) == f0, "desfazer pela linha de comando devolve arquivos e resolução")


def main():
    raiz = tempfile.mkdtemp(prefix="yakuza_opcoes_")
    try:
        c = Cena(raiz)
        for t in (t_opcoes, t_visual, t_ordens, t_servidor, t_launcher, t_pre, t_interrupcao, t_reparar_e_desfazer,
                  t_desfazer_resolucao, t_montagem):
            t(c)
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
    if "--reais" in sys.argv:
        t_reais()
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    for f in falhas:
        print("  - " + f)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
