"""Testes do anel de alcance das torres (torres.py). Só leitura nos pacotes; o que grava vai para pasta temporária.

    python testar_torres.py

Usa a base do elements.data do tema e os pacotes de caminhos.elements_oficial. Se existir
teste_alcance_torres\\teste14\\ (formato aprovado no jogo em 07/11/2026), compara o resultado com ele.
"""
import copy
import json
import os
import re
import struct
import sys
import tempfile
import traceback

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import torres as T  # noqa: E402
from pck import abrir_leitura  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # yakuza-pw (projeto.py)
import projeto as PJ  # noqa: E402

TEMA = json.load(open(os.path.join(AQUI, "tema.json"), encoding="utf-8"))
PCKS = TEMA["caminhos"]["elements_oficial"]
BASE = os.path.join(PJ.ELEMENTOS, "elements.data")
TESTE14 = os.path.join(os.path.dirname(AQUI), "teste_alcance_torres", "teste14")
RECEITA = T.ler_receita()
DADOS = open(BASE, "rb").read()
falhas = []


def caso(nome):
    def deco(f):
        try:
            f()
            print("ok  ", nome)
        except AssertionError as ex:
            falhas.append(nome)
            linha = traceback.extract_tb(ex.__traceback__)[-1]
            print("FALHOU", nome, "-", str(ex) or f"linha {linha.lineno}: {linha.line}")
        return f
    return deco


def erros_de(r, dados=DADOS, base_dir=AQUI):
    try:
        T.planejar(dados, PCKS, r, base_dir)
    except T.ReceitaTorresInvalida as ex:
        return "\n".join(ex.erros)
    raise AssertionError("era esperado um erro de receita")


def _linha(r):
    r = copy.deepcopy(r)
    if r.get("variantes"):
        r["variante_ativa"] = "linha"
    return r


# PLANO: o formato da v1.0.0 (variante linha), base dos testes do formato do .ecm e dos soltos.
# PLANO_ATIVO: a variante ativa da receita (desde 22/11/2026, a tracejada_degrade aprovada na TW).
PLANO = T.planejar(DADOS, PCKS, _linha(RECEITA))
PLANO_ATIVO = T.planejar(DADOS, PCKS, RECEITA)


@caso("receita inicial: 13 torres, 6 .ecm, 3 soltos")
def _():
    assert sorted(i for i, *_ in PLANO.trocas) == sorted(
        [10021, 10024, 57641, 57642, 59980, 59981, 59277, 59278, 10022, 10025, 43277, 10023, 10026])
    assert len(PLANO.ecms) == 6
    assert sorted(PLANO.soltos) == ["gfx\\textures\\yakuza_alcance\\anel_fino.tga",
                                    "gfx\\yakuza_alcance\\anel_azul.gfx", "gfx\\yakuza_alcance\\anel_vermelho.gfx"]
    assert not any(n.endswith(".ecm") for n in PLANO.copias)


@caso("Torre de Defesa 53268 não muda")
def _():
    assert 53268 not in {i for i, *_ in PLANO.trocas}


@caso("geração reproduzível (duas vezes, bytes iguais)")
def _():
    p2 = T.planejar(DADOS, PCKS, _linha(RECEITA))
    assert p2.ecms == PLANO.ecms and p2.copias == PLANO.copias and p2.soltos == PLANO.soltos
    assert p2.trocas == PLANO.trocas


@caso(".ecm igual ao original fora do CoGfxNum, dos blocos novos e dos dois caminhos")
def _():
    models = abrir_leitura(os.path.join(PCKS, "models.pck"))
    rec = PLANO.rec
    for m in rec.modelos:
        orig = models.read_name(rec.caminho_original(m)).decode("gbk")
        novo = PLANO.ecms[rec.caminho_ecm(m)].decode("gbk")
        tirar = lambda t: re.sub(r"(CoGfxNum|SkinModelPath|AddiSkinPath): [^\r\n]*", r"\1", t)  # noqa: E731
        # os blocos novos ficam logo depois de ComActCount (o original tem outros eventos dentro das ações)
        a = re.search(r"ComActCount: \d+\r?\n", novo).end()
        n_linhas = 16 * len(m["raios"])
        partes = novo[a:].split("\n", n_linhas)
        blocos = "\n".join(partes[:n_linhas]) + "\n"
        sem = novo[:a] + partes[n_linhas]
        assert tirar(sem) == tirar(orig), m["nome"]
        assert blocos.count("EventType: 100") == len(m["raios"])
        assert f"CoGfxNum: {len(m['raios'])}" in novo
        fx = re.findall(r"FxFilePath: (.*?)\r?\n", blocos)
        assert fx == [f"yakuza_alcance\\anel_{m['time']}.gfx"] * len(m["raios"]) and ".." not in "".join(fx)
        esc = [float(x) for x in re.findall(r"GfxScale: ([\d.]+)", blocos)]
        assert [round(e * rec.raio_linha, 3) for e in esc] == [float(r) for r in m["raios"]]
        assert re.search(r"SkinModelPath: shaders\\npcs\\alcance_yakuza\\", novo)
        assert f"AddiSkinPath: shaders\\npcs\\alcance_yakuza\\{m['pasta']}\\{m['nome']}.ski" in novo
    models.close()


@caso("os .gfx soltos só diferem do modelo na linha Color, e são v103")
def _():
    modelo = open(PLANO.rec.modelo_gfx, "rb").read().split(b"\n")
    for time, cor in (("vermelho", T.cor_int("C8FF3A2A")), ("azul", T.cor_int("C82A8CFF"))):
        g = PLANO.soltos[f"gfx\\yakuza_alcance\\anel_{time}.gfx"].split(b"\n")
        dif = [(a, b) for a, b in zip(modelo, g) if a != b]
        assert len(g) == len(modelo) and len(dif) <= 1
        assert re.search(rb"^Color: " + str(cor).encode(), b"\n".join(g), re.M), time
        assert b"MOXTVersion: 103" in b"\n".join(g)


@caso("trocas: só o file_model das 13 torres muda no elements.data")
def _():
    d = bytearray(DADOS)
    T.aplicar(d, PLANO)
    T.conferir_trocas(d, PLANO)
    fim = 0
    for ini, f in PLANO.faixas():
        assert d[fim:ini] == DADOS[fim:ini]
        fim = f
    assert d[fim:] == DADOS[fim:] and len(d) == len(DADOS)


@caso("pacote de apoio: entradas originais iguais + as novas")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        destino = os.path.join(tmp, "shaders.pck")
        T.gravar_pacote_apoio(destino, os.path.join(PCKS, "shaders.pck"), PLANO)
        g = abrir_leitura(destino)
        nomes = set(g.names())
        g.close()
        assert set(PLANO.entradas_apoio) <= nomes


@caso("igual ao formato aprovado no jogo (teste14)")
def _():
    if not os.path.isdir(TESTE14):
        print("      (teste14 ausente; comparação pulada)")
        return
    g = abrir_leitura(os.path.join(TESTE14, "shaders.pck"))
    aprovadas = {n: g.read_name(n) for n in g.names() if n.startswith("shaders\\npcs\\alcance_yakuza\\")}
    g.close()
    # a rodada 14 tinha o nível 1 com dois anéis (30 + 35 m); a receita real pode estar com um só
    r14 = _linha(RECEITA)
    for m in r14["modelos"]:
        if m["pasta"] == "箭塔一级":
            m["raios"] = [30.0, 35.0]
    plano14 = T.planejar(DADOS, PCKS, r14)
    geradas = {n.lower(): d for n, d in plano14.entradas_apoio.items()}
    assert set(aprovadas) == set(geradas), sorted(set(aprovadas) ^ set(geradas))[:5]
    dif = [n for n in aprovadas if aprovadas[n] != geradas[n]]
    assert not dif, dif[:5]
    for rel, pasta in (("gfx\\yakuza_alcance\\anel_vermelho.gfx", "gfx"), ("gfx\\yakuza_alcance\\anel_azul.gfx", "gfx"),
                       ("gfx\\textures\\yakuza_alcance\\anel_fino.tga", "tex")):
        assert open(os.path.join(TESTE14, pasta, os.path.basename(rel)), "rb").read() == PLANO.soltos[rel], rel


# ---------------------------------------------------------------- validações (2.8)

@caso("validação: modelo diferente")
def _():
    d = bytearray(DADOS)
    reg = next(off for i, off, *_ in PLANO.trocas if i == 10022) - T.M_MODELO
    novo = b"models\\npcs\\outro\\outro.ecm"
    d[reg + T.M_MODELO:reg + T.M_MODELO + 128] = novo + b"\0" * (128 - len(novo))
    assert "torre 10022: não encontrada com o modelo original" in erros_de(RECEITA, bytes(d))


@caso("validação: alcance diferente")
def _():
    d = bytearray(DADOS)
    reg = next(off for i, off, *_ in PLANO.trocas if i == 10022) - T.M_MODELO
    struct.pack_into("<f", d, reg + T.M_ATAQUE, 50.0)
    e = erros_de(RECEITA, bytes(d))
    assert "torre 10022: alcance no elements.data é ataque 50" in e and "espera 47 / 47" in e


@caso("validação: id inexistente")
def _():
    r = copy.deepcopy(RECEITA)
    r["modelos"][0]["torres"].append({"id": 999999, "ataque": 35.0, "agressao": 30.0})
    assert "torre 999999: não encontrada" in erros_de(r)


@caso("validação: caminho longo demais")
def _():
    r = copy.deepcopy(RECEITA)
    r["pasta_apoio"] = "shaders\\" + "x" * 130
    assert "caminho longo demais" in erros_de(r)


@caso("validação: .gfx v124")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "torres"))
        txt = open(PLANO.rec.modelo_gfx, "rb").read().replace(b"MOXTVersion: 103", b"MOXTVersion: 124", 1)
        open(os.path.join(tmp, "torres", "anel_modelo.gfx"), "wb").write(txt)
        open(os.path.join(tmp, "torres", "anel_fino.tga"), "wb").write(b"x")
        assert "MOXTVersion 124" in erros_de(RECEITA, base_dir=tmp)


@caso("validação: time sem cor")
def _():
    r = copy.deepcopy(RECEITA)
    del r["efeito"]["cores"]["azul"]
    assert "o time 'azul' não tem cor" in erros_de(r)


@caso("validação: pacote público recusado e todos os erros listados")
def _():
    r = copy.deepcopy(RECEITA)
    r["pacote_apoio"] = "gfx.pck"
    del r["efeito"]["cores"]["azul"]
    e = erros_de(r)
    assert "pacote público" in e and "não tem cor" in e


# ---------------------------------------------------------------- montagem do elements.data (grupo 3)

import elementos as EL  # noqa: E402

# referência sem anel e com a base atual: o elements.data público (só skins) publicado na v1.2.0
PUBLICA = os.path.join(PJ.DIST_PUBLICA, "v1.2.0", "versao.json")


def receita_com(tmp, ativo):
    """Cópia da receita real com 'ativo' forçado (o arquivo real pode estar ligado ou desligado)."""
    r = copy.deepcopy(RECEITA)
    r["ativo"] = ativo
    p = os.path.join(tmp, f"torres_alcance_{'ativa' if ativo else 'inativa'}.json")
    json.dump(r, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    return p


def receita_ativa(tmp):
    return receita_com(tmp, True)


@caso("receita inativa: elements.data e assinatura como se o anel não existisse, sem soltos")
def _():
    ref = json.load(open(PUBLICA, encoding="utf-8"))["skins_publicas"]
    with tempfile.TemporaryDirectory() as tmp:
        inativa = receita_com(tmp, False)
        # a receita pública pode ter crescido depois da v1.2.0: usa a registrada nela
        skins_b2 = os.path.join(tmp, "skins_ref.json")
        json.dump({"skins": [{k: v for k, v in s.items() if k in ("alvo", "origem", "subtipo")}
                             for s in ref["detalhes"]]},
                  open(skins_b2, "w", encoding="utf-8"), ensure_ascii=False)
        saida = os.path.join(tmp, "saida")
        info = EL.montar(saida, PCKS, receita=skins_b2, mostrar=None, receita_torres=inativa)
        assert "torres" not in info
        assert not os.path.exists(os.path.join(saida, EL.PASTA_SOLTOS))
        assert EL.arquivos_extras(info) == {}
        # "como se não existisse": igual à montagem sem as torres e com a assinatura sem o resumo das torres
        sem = EL.montar(os.path.join(tmp, "sem"), PCKS, receita=skins_b2, mostrar=None, com_torres=False)
        assert info["sha256"] == sem["sha256"], "elements.data mudou"
        esperada = EL.assinatura(EL.conferir_base()["md5"], EL.SA.ler_receita(skins_b2))
        assert info["assinatura"] == esperada, "assinatura mudou"
        assert EL.assinatura_atual(receita=skins_b2, pasta_pcks=PCKS, receita_torres=inativa) == esperada
        # com a mesma base da referência, também é igual ao publicado nela
        if ref["base_md5"] == EL.conferir_base()["md5"]:
            assert info["sha256"] == ref["sha256"] and esperada == ref["assinatura"]


@caso("receita ativa: elements.data, pacote de apoio e soltos em saida, conferidos")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        r = receita_ativa(tmp)
        saida = os.path.join(tmp, "saida")
        info = EL.montar(saida, PCKS, mostrar=None, receita_torres=r)
        t = info["torres"]
        assert len(t["torres"]) == 13 and t["pacote_apoio"]["nome"] == "shaders.pck"
        extras = EL.arquivos_extras(info)
        assert sorted(extras) == sorted(["shaders.pck"] + [os.path.join("soltos", s) for s in PLANO_ATIVO.soltos])
        EL.ler_info_saida(saida)  # confere tudo contra o elements.json
        # assinatura muda com a receita ativa e bate com a assinatura_atual
        assert info["assinatura"] == EL.assinatura_atual(pasta_pcks=PCKS, receita_torres=r)
        assert info["assinatura"] != EL.assinatura_atual(pasta_pcks=PCKS, receita_torres=receita_com(tmp, False))
        # o elements.data só difere da base no file_model das torres e nas armas das skins (conferido no montar)
        assert EL.destino_no_jogo(os.path.join("soltos", "gfx", "yakuza_alcance", "anel_azul.gfx")) == \
            os.path.join("gfx", "yakuza_alcance", "anel_azul.gfx")
        assert EL.destino_no_jogo("shaders.pck") == "shaders.pck"
        # solto adulterado é recusado
        um_solto = sorted(n for n in PLANO_ATIVO.soltos if n.endswith(".gfx"))[0]
        alvo = os.path.join(saida, "soltos", um_solto)
        assert os.path.isfile(alvo), alvo
        open(alvo, "ab").write(b" ")
        try:
            EL.ler_info_saida(saida)
            raise AssertionError("solto adulterado não foi recusado")
        except EL.ErroElementos:
            pass
        # remontar inativa limpa os soltos
        EL.montar(saida, PCKS, mostrar=None, receita_torres=receita_com(tmp, False))
        assert not os.path.exists(os.path.join(saida, "soltos"))


@caso("receita ativa com erro: saida não é alterada")
def _():
    with tempfile.TemporaryDirectory() as tmp:
        r = copy.deepcopy(RECEITA)
        r["ativo"] = True
        r["modelos"][0]["torres"].append({"id": 999999, "ataque": 35.0, "agressao": 30.0})
        p = os.path.join(tmp, "r.json")
        json.dump(r, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        saida = os.path.join(tmp, "saida")
        os.makedirs(saida)
        try:
            EL.montar(saida, PCKS, mostrar=None, receita_torres=p)
            raise AssertionError("era esperado erro")
        except EL.ErroElementos as ex:
            assert "999999" in str(ex)
        assert os.listdir(saida) == []


# ---------------------------------------------------------------- variantes de desenho (anel-torres-legivel)

EXTRAS_DIST = PJ.DIST_EXTRAS
V100 = os.path.join(EXTRAS_DIST, "v1.0.0", "elementos.json")


def com_variante(nome, r=None):
    r = copy.deepcopy(r or RECEITA)
    r["variante_ativa"] = nome
    return r


PLANOS = {v: T.planejar(DADOS, PCKS, com_variante(v)) for v in ("linha", "area", "tracejada_perto")}


@caso("variante linha: elements.data, pacote de apoio, soltos e assinatura iguais aos da v1.0.0")
def _():
    v100 = json.load(open(V100, encoding="utf-8"))
    if v100["elementos"]["base"]["md5"] != EL.conferir_base()["md5"]:
        print("      (a base mudou depois da v1.0.0; comparação pulada)")
        return
    # desde 22/11/2026 a ativa é a tracejada_degrade; a linha continua sendo a volta segura igual à v1.0.0
    assert "linha" in RECEITA.get("variantes", {"linha": None})
    assert "variante" not in T.receita_normalizada(com_variante("linha"))
    sem_variantes = {k: v for k, v in RECEITA.items() if k not in ("variantes", "estilos", "variante_ativa")}
    assert T.receita_normalizada(sem_variantes) == T.receita_normalizada(com_variante("linha"))
    # a assinatura usa campos da receita de skins que o elementos.json não guarda: usa a receita real
    if sorted(s["alvo"] for s in EL.SA.ler_receita()) != sorted(s["alvo"] for s in v100["elementos"]["skins"]):
        print("      (a receita de skins mudou depois da v1.0.0; comparação pulada)")
        return
    with tempfile.TemporaryDirectory() as tmp:
        r = os.path.join(tmp, "r.json")
        json.dump({**com_variante("linha"), "ativo": True}, open(r, "w", encoding="utf-8"), ensure_ascii=False)
        info = EL.montar(os.path.join(tmp, "saida"), PCKS, mostrar=None, receita_torres=r)
        t, t100 = info["torres"], v100["elementos"]["torres"]
        assert info["sha256"] == v100["sha256"], "elements.data mudou"
        assert info["assinatura"] == v100["elementos"]["assinatura"], "assinatura mudou"
        assert t["pacote_apoio"] == t100["pacote_apoio"], "pacote de apoio mudou"
        assert t["soltos"] == t100["soltos"], "soltos mudaram"
        assert t["variante"] == "linha"


@caso("variantes area e tracejada_perto: reproduzíveis e com o conjunto exato de soltos")
def _():
    g, tx = "gfx\\yakuza_alcance\\", "gfx\\textures\\yakuza_alcance\\"
    esperado = {
        "area": [g + f"anel_{c}_{e}.gfx" for c in ("azul", "vermelho") for e in ("area_borda", "area_franja")]
        + [tx + "area_borda.tga", tx + "area_franja.tga"],
        "tracejada_perto": [g + f"anel_{c}_linha_perto_{r}.gfx" for c in ("azul", "vermelho") for r in (30, 35, 47)]
        + [g + f"anel_{c}_tracejada_perto_35.gfx" for c in ("azul", "vermelho")]
        + [tx + "anel_fino.tga", tx + "anel_tracejado.tga"],
    }
    for v, nomes in esperado.items():
        p = PLANOS[v]
        assert sorted(p.soltos) == sorted(nomes), (v, sorted(set(p.soltos) ^ set(nomes)))
        p2 = T.planejar(DADOS, PCKS, com_variante(v))
        assert p2.ecms == p.ecms and p2.soltos == p.soltos and p2.trocas == p.trocas, v
        assert p.trocas == PLANO.trocas and p.copias == PLANO.copias, v   # muda só o desenho
        # cada .ecm cita só .gfx que estão nos soltos, e cada .gfx cita uma textura que está nos soltos
        for n, ecm in p.ecms.items():
            for fx in re.findall(rb"FxFilePath: (yakuza_alcance\\[^\r\n]*)", ecm):  # os do original ficam
                assert "gfx\\" + fx.decode("gbk") in p.soltos, (v, n, fx)
        for n, d in p.soltos.items():
            if n.endswith(".gfx"):
                tex = re.search(rb"^TexFile: ([^\r\n]*)", d, re.M).group(1).decode("gbk")
                assert "gfx\\textures\\" + tex in p.soltos, (v, n, tex)


@caso("variante ativa: tracejada_degrade aprovada na TW, raio+20→70 m e alfa 8C")
def _():
    assert RECEITA["variante_ativa"] == "tracejada_degrade"
    g, tx = "gfx\\yakuza_alcance\\", "gfx\\textures\\yakuza_alcance\\"
    esperado = ([g + f"anel_{c}_linha_degrade_{r}.gfx" for c in ("azul", "vermelho") for r in (30, 35, 47)]
                + [g + f"anel_{c}_tracejada_degrade_35.gfx" for c in ("azul", "vermelho")]
                + [tx + "anel_fino.tga", tx + "anel_tracejado.tga"])
    assert sorted(PLANO_ATIVO.soltos) == sorted(esperado), sorted(set(PLANO_ATIVO.soltos) ^ set(esperado))
    assert PLANO_ATIVO.trocas == PLANO.trocas and PLANO_ATIVO.copias == PLANO.copias  # muda só o desenho
    for n, d in PLANO_ATIVO.soltos.items():
        if not n.endswith(".gfx"):
            continue
        raio = float(re.search(r"_(\d+)\.gfx$", n).group(1))
        assert re.search(rb"^FadeByDist: 1", d, re.M) and re.search(rb"^DestBlend: 6", d, re.M), n
        ini = float(re.search(rb"^FadeStart: ([\d.]+)", d, re.M).group(1))
        fim = float(re.search(rb"^FadeEnd: ([\d.]+)", d, re.M).group(1))
        assert (ini, fim) == (raio + 20, raio + 70), (n, ini, fim)
        cor = int(re.search(rb"^Color: (-?\d+)", d, re.M).group(1)) & 0xFFFFFFFF
        assert cor >> 24 == 0x8C, (n, hex(cor))


@caso("variantes: GfxScale põe a borda no raio, e o nível 1 usa os dois papéis")
def _():
    for v, papeis in (("area", ("area_borda", "area_franja")), ("tracejada_perto", ("linha_perto", "tracejada_perto"))):
        rec = PLANOS[v].rec
        for m in rec.modelos:
            ev = rec.eventos(m)
            assert len(ev) == len(m["raios"])
            for (fx, esc), raio, papel in zip(ev, m["raios"], papeis):
                assert f"_{papel}" in fx, (v, m["nome"], fx)
                assert abs(esc * rec.estilos[papel]["raio_linha"] - raio) < 1e-9


@caso("variantes: cada .gfx difere do modelo só em Color, TexFile, mistura e fade")
def _():
    modelo = open(PLANO.rec.modelo_gfx, "rb").read().split(b"\n")
    permitidos = (b"Color:", b"TexFile:", b"SrcBlend:", b"DestBlend:", b"FadeByDist:", b"FadeStart:", b"FadeEnd:")
    for v in ("area", "tracejada_perto"):
        for n, d in PLANOS[v].soltos.items():
            if not n.endswith(".gfx"):
                continue
            g = d.split(b"\n")
            assert len(g) == len(modelo), n
            dif = [b for a, b in zip(modelo, g) if a != b]
            assert all(b.startswith(permitidos) for b in dif), (n, dif)
            assert re.search(rb"^DestBlend: 6", d, re.M), n                  # mistura alfa
            com_fade = "_perto_" in n
            assert bool(re.search(rb"^FadeByDist: 1", d, re.M)) == com_fade, n
            if com_fade:
                raio = float(re.search(r"_(\d+)\.gfx$", n).group(1))
                ini = float(re.search(rb"^FadeStart: ([\d.]+)", d, re.M).group(1))
                fim = float(re.search(rb"^FadeEnd: ([\d.]+)", d, re.M).group(1))
                estilo = "tracejada_perto" if "_tracejada_perto_" in n else "linha_perto"
                f0, f1 = RECEITA["estilos"][estilo]["fade"]
                assert (ini, fim) == (raio + f0, raio + f1), (n, ini, fim)
            cor = re.search(rb"^Color: (-?\d+)", d, re.M).group(1)
            assert cor == str(T.cor_int("C8FF3A2A" if "vermelho" in n else "C82A8CFF")).encode(), n


@caso("variantes: texturas reproduzíveis e anel_fino.tga intacto")
def _():
    sys.path.insert(0, os.path.join(AQUI, "torres"))
    import gerar_textura as GT
    import io
    for nome, f in GT.TEXTURAS.items():
        buf = io.BytesIO()
        f().save(buf, format="TGA")
        assert buf.getvalue() == open(os.path.join(AQUI, "torres", nome), "rb").read(), nome
    assert T.sha256(open(os.path.join(AQUI, "torres", "anel_fino.tga"), "rb").read()) == \
        "1929564038853fafe690b0d45e9a654f78297d4d9f8d5295e8ad82d8a4d27655"


@caso("validação: variante inexistente e estilo inexistente")
def _():
    assert "variante_ativa 'nenhuma' não existe" in erros_de(com_variante("nenhuma"))
    r = com_variante("area")
    r["variantes"]["area"]["ataque"] = "sumiu"
    assert "o estilo 'sumiu' do papel ataque não existe" in erros_de(r)


@caso("validação: mistura inválida, fade invertido, alfa inválido e todos os erros listados")
def _():
    r = com_variante("tracejada_perto")
    r["estilos"]["linha_perto"]["mistura"] = "multiplicar"
    r["estilos"]["tracejada_perto"]["fade"] = [20.0, 10.0]
    r["estilos"]["area_borda"]["alfa"] = "XYZ"
    e = erros_de(r)
    assert "mistura 'multiplicar' inválida" in e and "fade [20.0, 10.0] inválido" in e and "alfa 'XYZ' inválido" in e


@caso("validação: franja com raios incompatíveis")
def _():
    r = com_variante("area")
    for m in r["modelos"]:
        if m["pasta"] == "箭塔一级":
            m["raios"] = [30.0, 40.0]
            for t in m["torres"]:
                t["ataque"] = 40.0
    e = erros_de(r)
    assert "o estilo area_franja só serve para raios na razão 30/35" in e and "[30.0, 40.0]" in e


@caso("variantes A/B/C: margem, degradê e camadas (linha fraca sem fade + reforço com fade)")
def _():
    for v in ("tracejada_margem", "tracejada_degrade"):
        f = RECEITA["estilos"]["linha_" + v.split("_")[1]]["fade"]
        p = T.planejar(DADOS, PCKS, com_variante(v))
        g = p.soltos[f"gfx\\yakuza_alcance\\anel_vermelho_linha_{v.split('_')[1]}_30.gfx"]
        assert re.search(rb"^FadeStart: " + f"{30 + f[0]:.6f}".encode(), g, re.M), v
        assert re.search(rb"^FadeEnd: " + f"{30 + f[1]:.6f}".encode(), g, re.M), v
    p = T.planejar(DADOS, PCKS, com_variante("tracejada_camadas"))
    rec = p.rec
    for m in rec.modelos:
        ev = rec.eventos(m)
        assert len(ev) == 2 * len(m["raios"]), (m["nome"], ev)
        assert f"CoGfxNum: {len(ev)}".encode() in p.ecms[rec.caminho_ecm(m)]
        # base (sem fade) antes do reforço (com fade), no mesmo raio
        assert ev[0][0].endswith("_linha_base.gfx") and "_linha_perto_" in ev[1][0] and ev[0][1] == ev[1][1]
    base = p.soltos["gfx\\yakuza_alcance\\anel_vermelho_linha_base.gfx"]
    assert re.search(rb"^FadeByDist: 0", base, re.M)
    cor = int(re.search(rb"^Color: (-?\d+)", base, re.M).group(1)) & 0xFFFFFFFF
    assert cor >> 24 == 0x50 and cor & 0xFFFFFF == 0xFF3A2A, hex(cor)
    assert T.planejar(DADOS, PCKS, com_variante("tracejada_camadas")).soltos == p.soltos


@caso("validação: estilo inexistente numa camada")
def _():
    r = com_variante("tracejada_camadas")
    r["variantes"]["tracejada_camadas"]["agressao"] = ["linha_base", "sumiu"]
    assert "o estilo 'sumiu' do papel agressao não existe" in erros_de(r)


@caso("validação: estilo linha diferente do efeito é recusado")
def _():
    r = com_variante("linha")
    r["estilos"]["linha"]["mistura"] = "alfa"
    assert "estilo linha: tem de ser igual ao efeito" in erros_de(r)


print()
if falhas:
    sys.exit(f"{len(falhas)} teste(s) falharam: {falhas}")
print("todos os testes passaram")
