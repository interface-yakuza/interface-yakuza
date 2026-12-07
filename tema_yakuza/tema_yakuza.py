"""Tema YAKUZA para o The Classic PW 1.2.6 (surfaces.pck + interfaces.pck + gfx.pck).

Uso (na pasta tema_yakuza):
    python tema_yakuza.py versionar                     (uma vez) distribuicao\\*.pck -> distribuicao\\v0.1.0\\
    python tema_yakuza.py verificar
    python tema_yakuza.py gerar <slot> [<slot> ...]     gera uma versão nova de cada slot
    python tema_yakuza.py gerar --todos [--novos] [--sim]
    python tema_yakuza.py prancha                       miniaturas de todas as versões
    python tema_yakuza.py aprovar <slot> <versão>       ex.: aprovar carregamento_07 2
    python tema_yakuza.py empacotar                     monta saida\\surfaces.pck, interfaces.pck, gfx.pck + prévias
    python tema_yakuza.py calibrar                      monta saida\\surfaces_calibracao.pck
    python tema_yakuza.py instalar [--pacote ARQ]       copia os pacotes de saida\\ para o jogo
    python tema_yakuza.py publicar <versão> [--logo-cla]  ex.: publicar v0.1.1 -> distribuicao\\v0.1.1\\
    python tema_yakuza.py restaurar [--versao vX.Y.Z]   volta o jogo para uma versão publicada (padrão: a base)
    python tema_yakuza.py sincronizar [--origem PASTA]  puxa do servidor o que o tema não personaliza;
                                                        publica nova versão só se o servidor mudou

Logo do clã (tema.json -> logo_cla, hoje o 24_oni): por padrão NÃO é aplicado. Use --logo-cla em
instalar/restaurar/sincronizar para aplicá-lo no jogo, ou publicar --logo-cla para embuti-lo na versão.
    python tema_yakuza.py empacotar --origem PASTA      empacota incluindo a camada do servidor

Efeitos do gfx.pck (pasta efeitos\\, sempre aplicados no empacotar):
    python tema_yakuza.py efeitos listar
    python tema_yakuza.py efeitos importar --de PCK --grupo G --feature F CAMINHO [CAMINHO ...]

elements.data da interface (base oficial em elementos\\ + skins_armas.json, montado no empacotar,
instalado em data\\ com os pacotes e incluído nas versões publicadas):
    python tema_yakuza.py elementos importar [--de PASTA]   (padrão: caminhos.elements_oficial)

A base de empacotamento é a versão `versao_base` do tema.json (distribuicao\\<versão>\\).
A chave da API é lida só das variáveis de ambiente OPENAI_API_KEY / GEMINI_API_KEY.
"""
import argparse
import base64
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
except ImportError:
    sys.exit("Faltam dependências. Rode: python -m pip install pillow numpy")

from pck import Pck, PckError, gravar_com_trocas, gravar_novo
import efeitos as EF
import mapas as MP
import servidor as SV
import elementos as EL
import cores_cla as CC
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # yakuza-pw (projeto.py)
import projeto as PJ  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
APROVADA = os.path.join(AQUI, "arte", "aprovada")
SAIDA = PJ.SAIDA_TEMA
ENV_KEYS = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}


def carregar_json(nome):
    with open(os.path.join(AQUI, nome), encoding="utf-8") as f:
        return json.load(f)


TEMA = carregar_json("tema.json")
# local.json (opcional, fora do git): caminhos deste PC e receitas extras (extras_tema: [arquivo.py, ...])
LOCAL = carregar_json("local.json") if os.path.isfile(os.path.join(AQUI, "local.json")) else {}
TEMA["caminhos"].update(LOCAL.get("caminhos") or {})


def _absoluto(c):
    """Caminho do tema.json/local.json: relativo à pasta do tema, ou absoluto (instalações do jogo)."""
    return os.path.normpath(os.path.join(AQUI, c)) if isinstance(c, str) and c else c


TEMA["caminhos"] = {k: _absoluto(v) for k, v in TEMA["caminhos"].items()}
# pastas do projeto (projeto.py), a menos que o local.json do tema diga outra coisa
for _k, _v in (("distribuicao", PJ.DIST_PUBLICA), ("distribuicao_extras", PJ.DIST_EXTRAS), ("material", PJ.MATERIAL),
               ("referencia", os.path.join(PJ.REFERENCIA_ESTILO, "referência.jpeg"))):
    TEMA["caminhos"].setdefault(_k, _v)
for _sec, _k in (("materiais", "referencia"), ("bosses", "referencia_world")):
    if TEMA.get("mapas", {}).get(_sec, {}).get(_k):
        TEMA["mapas"][_sec][_k] = _absoluto(TEMA["mapas"][_sec][_k])
# material de trabalho (variantes geradas, pranchas): fora do repositório, em caminhos.material
MATERIAL = TEMA["caminhos"].get("material") or os.path.join(AQUI, "material")
GERADA = os.path.join(MATERIAL, "arte", "gerada")
PRANCHAS = os.path.join(MATERIAL, "pranchas")
SLOTS = carregar_json("slots.json")["slots"]  # o que o pacote do tema usa
# slots de opção do instalador (estilos dos painéis, imagem do grupo): geram, aprovam e entram em prancha pelo id,
# mas nunca no pacote padrão do tema (não estão em SLOTS)
SLOTS_VISUAL = carregar_json("slots_visual.json")["slots"] if os.path.isfile(os.path.join(AQUI, "slots_visual.json")) else []
SLOT = {s["id"]: s for s in SLOTS + SLOTS_VISUAL}


PACOTES = ("surfaces.pck", "interfaces.pck", "gfx.pck", "trees.pck")
PACOTES_TEMA = ("surfaces.pck", "interfaces.pck", "gfx.pck")  # os que o tema monta (trees.pck fica o da base)
ARQUIVOS_TEMA = PACOTES_TEMA + ("elements.data",)  # + elements.data (base oficial + skins), vai para data\ no jogo


RE_VERSAO = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:-([a-z]+\d*))?")


def pasta_versao(versao):
    return os.path.join(TEMA["caminhos"]["distribuicao"], versao)


def pasta_extras(versao):
    """Distribuição com extras da versão: elements.data + elementos.json (fora da pasta pública)."""
    return os.path.join(TEMA["caminhos"]["distribuicao_extras"], versao)


def caminho_arquivo_versao(versao, nome):
    """Onde está o arquivo da versão: o elements.data, o pacote de apoio e os soltos ficam na distribuição com extras."""
    if nome not in PACOTES and os.path.isfile(os.path.join(pasta_extras(versao), "elementos.json")):
        return os.path.join(pasta_extras(versao), nome)
    return os.path.join(pasta_versao(versao), nome)


def usa_base_recriada():
    """A base vem do pacote de dados (entradas\\base\\dados) quando ele existe; senão, da versão de partida."""
    return os.path.isfile(os.path.join(PJ.BASE_DADOS, "base.json"))


_BASE_PRONTA = []
_BASE_FORCADA = []  # pasta da base de partida usada pela geração do pacote de dados (base gerar)


def pasta_base():
    """Pasta dos 4 pacotes da base: a base recriada (servidor + pacote de dados, refeita só quando um dos dois muda)
    ou, sem o pacote de dados, a versão de partida (tema.json -> versao_base)."""
    if _BASE_FORCADA:
        return _BASE_FORCADA[0]
    if usa_base_recriada():
        if not _BASE_PRONTA:
            import base as BS
            try:
                r = BS.recriar(PJ.BASE_DADOS, caminho("elements_oficial"), PJ.SAIDA_BASE, log=lambda *_: None)
            except (BS.ErroBase, PckError, OSError) as ex:
                sys.exit(f"Base recriada: {ex}. Nada foi feito.")
            if not r["reaproveitada"]:
                print(f"Base recriada em {PJ.SAIDA_BASE} (servidor + pacote de dados)")
            for a in r["avisos"][:30]:
                print(f"  aviso da base: {a}")
            if len(r["avisos"]) > 30:
                print(f"  … e mais {len(r['avisos']) - 30} avisos (saida\\base\\base.json)")
            _BASE_PRONTA.append(r)
        return PJ.SAIDA_BASE
    if TEMA.get("versao_base"):
        return pasta_versao(TEMA["versao_base"])
    sys.exit(f"Falta o pacote de dados da base em {PJ.BASE_DADOS} (base.json). Ele vem no repositório; "
             "confira o clone. Nada foi feito.")


def descricao_base():
    if _BASE_FORCADA:
        return f"base de partida ({_BASE_FORCADA[0]})"
    return "base recriada" if usa_base_recriada() else f"versão base {TEMA['versao_base']}"


def identidade_base():
    """Identifica a base atual sem ler os pacotes inteiros (para reaproveitar o que foi montado com ela)."""
    if _BASE_FORCADA:
        p = os.path.join(_BASE_FORCADA[0], "gfx.pck")
        return f"partida:{os.path.getsize(p)}:{os.stat(p).st_mtime_ns}"
    if usa_base_recriada():
        pasta_base()
        with open(os.path.join(PJ.SAIDA_BASE, "base.json"), "rb") as f:
            return "recriada:" + hashlib.sha256(f.read()).hexdigest()
    pasta_base()  # sem pacote de dados nem versao_base, para explicando o que falta
    return ler_versao(TEMA["versao_base"])["pacotes"]["gfx.pck"]["sha256"]


def pacote_base(nome):
    """(caminho, {tamanho, sha256}) de um pacote da base, conferido."""
    if usa_base_recriada():
        p = os.path.join(pasta_base(), nome)
        return p, descrever_pacote(p)
    pasta_base()
    conferir_versao(TEMA["versao_base"], (nome,))
    return os.path.join(pasta_versao(TEMA["versao_base"]), nome), dict(ler_versao(TEMA["versao_base"])["pacotes"][nome])


def caminho(chave):
    if chave == "base_pck":
        return os.path.join(pasta_base(), "surfaces.pck")
    if chave == "interfaces_pck":
        return os.path.join(pasta_base(), "interfaces.pck")
    if chave == "gfx_pck":
        return os.path.join(pasta_base(), "gfx.pck")
    if chave == "efeitos":
        return os.path.join(AQUI, "efeitos")  # o manifesto (efeitos.json); os arquivos ficam em entradas\\
    return TEMA["caminhos"][chave]


# ================================================================ utilidades

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 22), b""):
            h.update(bloco)
    return h.hexdigest()


def carimbo(path):
    st = os.stat(path)
    return (st.st_size, st.st_mtime)


def abrir_imagem(data):
    im = Image.open(io.BytesIO(data))
    im.load()
    return im


def tem_transparencia(im):
    if "A" not in im.getbands():
        return False
    return int(np.asarray(im.getchannel("A")).min()) < 250


def info_tga(data):
    """(tipo, bpp, origem_topo) a partir do cabeçalho TGA."""
    return data[2], data[16], bool(data[17] & 0x20)


def versoes(slot_id):
    pat = re.compile(re.escape(slot_id) + r"_v(\d+)\.png$")
    vs = []
    for n in os.listdir(GERADA):
        m = pat.match(n)
        if m:
            vs.append(int(m.group(1)))
    return sorted(vs)


def aprovada(slot_id):
    p = os.path.join(APROVADA, slot_id + ".png")
    return p if os.path.isfile(p) else None


def agora():
    return datetime.datetime.now().isoformat(timespec="seconds")


# ================================================================ versões (distribuicao\vX.Y.Z\)

def ler_versao(versao):
    meta_path = os.path.join(pasta_versao(versao), "versao.json")
    if not os.path.isfile(meta_path):
        sys.exit(f"Versão {versao} não encontrada ({meta_path}).\n"
                 "Se a pasta distribuicao ainda tem os .pck soltos, rode antes: python tema_yakuza.py versionar")
    with open(meta_path, encoding="utf-8") as f:
        meta = json.load(f)
    extras_json = os.path.join(pasta_extras(versao), "elementos.json")
    if os.path.isfile(extras_json):
        with open(extras_json, encoding="utf-8") as f:
            info = json.load(f)
        meta["elementos"] = info["elementos"]
        meta["pacotes"][EL.NOME] = {"tamanho": info["tamanho"], "sha256": info["sha256"]}
        if info.get("vinculado_a"):
            meta.setdefault("vinculados_a_origem", {})[EL.NOME] = info["vinculado_a"]
        # pacote de apoio e soltos das torres (só em memória; o versao.json público não os cita)
        meta["pacotes"].update(EL.arquivos_extras(info["elementos"]))
        for nome, v in (info.get("vinculados") or {}).items():
            meta.setdefault("vinculados_a_origem", {})[nome] = v
    return meta


_conferidas = set()


def conferir_versao(versao, pacotes=PACOTES_TEMA):
    """Confere tamanho e sha256 dos pacotes da versão contra o versao.json. Aborta se divergir."""
    meta = ler_versao(versao)
    for nome in pacotes:
        if (versao, nome) in _conferidas:
            continue
        p = caminho_arquivo_versao(versao, nome)
        esperado = meta["pacotes"].get(nome)
        if not esperado or not os.path.isfile(p):
            sys.exit(f"Versão {versao}: falta {nome}. Nada foi feito.")
        if os.path.getsize(p) != esperado["tamanho"] or sha256(p) != esperado["sha256"]:
            sys.exit(f"Versão {versao}: {nome} foi alterado (tamanho/hash não batem com o versao.json). "
                     "Nada foi feito.")
        _conferidas.add((versao, nome))
    return meta


def conferir_base():
    if usa_base_recriada():
        pasta_base()  # recria se o servidor ou o pacote de dados mudou; confere os dados com o base.json
        return
    pasta_base()
    conferir_versao(TEMA["versao_base"])


def entradas_locais():
    """[(o que é, caminho esperado, como obter)] das entradas locais que a montagem usa e que não estão no repositório
    (arquivos do jogo, do servidor ou de outras interfaces)."""
    if usa_base_recriada() or not TEMA.get("versao_base"):
        primeira = ("pacote de dados da base", os.path.join(PJ.BASE_DADOS, "base.json"),
                    "ele vem no repositório (entradas\\base\\dados); confira o clone")
    else:
        primeira = ("versão base da interface", os.path.join(pasta_versao(TEMA["versao_base"]), "versao.json"),
                    f"a pasta distribuicao\\{TEMA['versao_base']} (pacotes base Yakuza de partida) neste caminho")
    r = [primeira, ("base do elements.data", EL.BASE, "rode: python tema_yakuza.py elementos importar")]
    ev = TEMA.get("mapas", {}).get("eventos")
    r = r[:2] + [("mapa de instância", os.path.join(PJ.INSTANCIAS, n), "rode: python mapas_eventos.py --aplicar")
                 for n in (ev or {}).get("arquivos", [])]
    mat = TEMA.get("mapas", {}).get("materiais") or {}
    if mat:
        r.append(("tiles do mapa detalhado (interface de referência)", PJ.TILES,
                  "rode: python tema_yakuza.py mapas importar-tiles (lê a interface de referência)"))
    for e in carregar_json(os.path.join("efeitos", "efeitos.json"))["arquivos"]:
        r.append((f"efeito {e['caminho']} ({e['grupo']})", os.path.join(PJ.pasta_efeitos(e["grupo"]), e["caminho"]),
                  "rode: python tema_yakuza.py efeitos importar"))
    try:
        rt = EL.ler_receita_torres()
        if rt is not None:
            r.append(("pacote de apoio das torres", EL.caminho_apoio(rt["pacote_apoio"]),
                      "rode: python tema_yakuza.py elementos importar"))
    except (EL.ErroElementos, KeyError, ValueError):
        pass
    for slot in coberturas_ia():
        r.append((f"recorte da cobertura {slot}", os.path.join(PJ.COBERTURAS, f"{slot}_origem.png"),
                  f"rode: python tema_yakuza.py mapas recorte-cobertura {slot}"))
    return r


def conferir_entradas_locais():
    """Para dizendo qual entrada local falta e onde colocá-la."""
    faltam = [(o, c, como) for o, c, como in entradas_locais() if c and not os.path.exists(c)]
    if faltam:
        sys.exit("Faltam entradas locais (arquivos que não estão no repositório); nada foi montado:\n"
                 + "\n".join(f"  - {o}: esperado em {c}\n    {como}" for o, c, como in faltam))


def descrever_pacote(path):
    return {"tamanho": os.path.getsize(path), "sha256": sha256(path)}


def cmd_versionar(args):
    dist = caminho("distribuicao")
    versao = TEMA.get("versao_base") or "v0.1.0"  # comando histórico (uma vez, em 02/11/2026)
    pasta = pasta_versao(versao)
    if os.path.exists(pasta):
        sys.exit(f"{pasta} já existe; nada foi movido.")
    soltos = {n: os.path.join(dist, n) for n in PACOTES}
    faltam = [n for n, p in soltos.items() if not os.path.isfile(p)]
    if faltam:
        sys.exit(f"Faltam em {dist}: {', '.join(faltam)}. Nada foi movido.")
    meta = {"versao": versao, "data": agora(), "origem": None,
            "descricao": "Tema Yakuza inicial (sem logo do clã). Backup e base de empacotamento.",
            "pacotes": {}}
    for n, p in soltos.items():
        print(f"  calculando hash de {n}...", flush=True)
        meta["pacotes"][n] = descrever_pacote(p)
    os.makedirs(pasta)
    for n, p in soltos.items():
        os.replace(p, os.path.join(pasta, n))  # mesmo disco: só renomeia
    with open(os.path.join(pasta, "versao.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"Versão {versao} criada em {pasta} ({len(PACOTES)} pacotes).")


def pacote_publicado_igual(nome, esperado):
    """Versão publicada mais antiga cujo <nome> tem o mesmo sha256/tamanho (pelo versao.json), ou None."""
    for v in versoes_publicadas():
        meta = ler_versao(v)
        p = caminho_arquivo_versao(v, nome)
        d = meta.get("pacotes", {}).get(nome)
        if d and d["sha256"] == esperado["sha256"] and d["tamanho"] == esperado["tamanho"] \
                and os.path.isfile(p) and os.path.getsize(p) == esperado["tamanho"]:
            return v
    return None


def tipos_originais(alvos):
    """{id da arma: subtipo na base oficial} (ex.: 14891 -> 'Besta'), para o texto da seção de skins do site."""
    el = EL.SA.Elementos(dados=open(EL.BASE, "rb").read())
    return {a: el.subtipos[el.arma_por_id[a].sub] for a in alvos if a in el.arma_por_id}


def descrever_skins_publicas(path, info):
    """Registro 'skins_publicas' do versao.json: o elements.data público (skins_armas_public.json), desde a v1.0.0.
    'detalhes' alimenta a seção de skins do site: nomes lidos do próprio elements.data e o subtipo da receita
    (nunca a 'nota' nem o modelo)."""
    try:
        receita = {s["alvo"]: s for s in EL.SA.ler_receita(EL.SA.RECEITA_PUBLICA)}
    except ValueError:
        receita = {}
    tipos = tipos_originais([s["alvo"] for s in info["skins"]])
    detalhes = []
    for s in info["skins"]:
        d = {"alvo": s["alvo"], "nome": s["nome"], "tipo": tipos.get(s["alvo"]), "origem": s["origem"],
             "origem_nome": s["origem_nome"]}
        if receita.get(s["alvo"], {}).get("subtipo"):
            d["subtipo"] = receita[s["alvo"]]["subtipo"]
        detalhes.append(d)
    return {"arquivo": EL.NOME, "tamanho": os.path.getsize(path), "sha256": sha256(path),
            "base_md5": info["base"]["md5"], "assinatura": info["assinatura"],
            "skins": [s["alvo"] for s in info["skins"]], "detalhes": detalhes}


def skins_publicas_igual(esperado):
    """Versão publicada cujo elements.data público (skins_publicas) tem o mesmo sha256/tamanho, ou None."""
    for v in versoes_publicadas():
        with open(os.path.join(pasta_versao(v), "versao.json"), encoding="utf-8") as f:
            d = json.load(f).get("skins_publicas")
        p = os.path.join(pasta_versao(v), EL.NOME)
        if d and d["sha256"] == esperado["sha256"] and d["tamanho"] == esperado["tamanho"] \
                and os.path.isfile(p) and os.path.getsize(p) == esperado["tamanho"]:
            return v
    return None


def gravar_skins_publicas(src, dst, info):
    """Copia (ou faz hardlink, se igual a um já publicado) o elements.data só com as skins e devolve o registro."""
    desc = descrever_skins_publicas(src, info)
    igual = skins_publicas_igual(desc)
    if igual:
        try:
            os.link(os.path.join(pasta_versao(igual), EL.NOME), dst)
            print(f"  {EL.NOME} só com as skins (público): hardlink para {igual} (mesmo hash)")
        except OSError:
            igual = None
    if not igual:
        print(f"  copiando {EL.NOME} só com as skins (público)...", flush=True)
        shutil.copyfile(src, dst)
    if os.path.getsize(dst) != desc["tamanho"] or sha256(dst) != desc["sha256"]:
        raise OSError(f"cópia do {EL.NOME} público corrompida")
    return {**desc, **({"vinculado_a": igual} if igual else {})}


def _retrato(pasta):
    """{caminho relativo: (tamanho, mtime)} dos arquivos da pasta (para provar que nada mudou)."""
    out = {}
    for raiz, _d, arqs in os.walk(pasta):
        for a in arqs:
            p = os.path.join(raiz, a)
            st = os.stat(p)
            out[os.path.relpath(p, pasta)] = (st.st_size, st.st_mtime_ns)
    return out


def cmd_skins_publicas(args):
    """Acrescenta, uma única vez, o elements.data público (skins_armas_public.json, sem o anel) a uma versão já
    publicada (a v1.0.0), conferindo a base e as skins contra o elementos.json da distribuição com extras da versão."""
    versao = args.versao
    pasta, extras_dir = pasta_versao(versao), pasta_extras(versao)
    vj_path = os.path.join(pasta, "versao.json")
    ej_path = os.path.join(extras_dir, "elementos.json")
    if not os.path.isfile(vj_path) or not os.path.isfile(ej_path):
        sys.exit(f"A versão {versao} precisa estar publicada, com a distribuição com extras. Nada foi alterado.")
    with open(vj_path, encoding="utf-8") as f:
        vj = json.load(f)
    if vj.get("skins_publicas") or os.path.exists(os.path.join(pasta, EL.NOME)):
        sys.exit(f"A {versao} já tem o {EL.NOME} público. Nada foi alterado.")
    with open(ej_path, encoding="utf-8") as f:
        el_versao = json.load(f)["elementos"]
    base = EL.conferir_base()
    if base["md5"] != el_versao["base"]["md5"]:
        sys.exit(f"A base oficial atual (md5 {base['md5'][:12]}…) não é a da {versao} "
                 f"({el_versao['base']['md5'][:12]}…). Nada foi alterado.")
    try:
        receita = EL.SA.ler_receita(EL.SA.RECEITA_PUBLICA)
    except ValueError as ex:
        sys.exit(f"ERRO: {ex} Nada foi alterado.")
    da_versao = {s["alvo"]: s for s in el_versao["skins"]}
    erros = [f"{s['alvo']} não está na {versao}" if s["alvo"] not in da_versao
             else f"{s['alvo']}: origem {s.get('origem')} na receita pública, {da_versao[s['alvo']]['origem']} na versão"
             for s in receita
             if s["alvo"] not in da_versao or s.get("origem") != da_versao[s["alvo"]]["origem"]]
    if erros:
        sys.exit("A receita pública não bate com as skins da versão: " + "; ".join(erros) + ". Nada foi alterado.")
    antes_pub, antes_priv = _retrato(pasta), _retrato(extras_dir)
    tmp = tempfile.mkdtemp(prefix="skins_publicas_", dir=SAIDA)
    try:
        info = EL.montar(tmp, EL.pasta_pacotes(TEMA["caminhos"]), receita=EL.SA.RECEITA_PUBLICA, mostrar=None,
                         com_torres=False)
        src = os.path.join(tmp, EL.NOME)
        validar_arquivo(src, EL.NOME)
        destino = os.path.join(pasta, EL.NOME)
        registro = gravar_skins_publicas(src, destino + ".novo", info)
        os.replace(destino + ".novo", destino)
        shutil.copyfile(vj_path, vj_path + ".bak")
        vj["skins_publicas"] = registro
        with open(vj_path + ".novo", "w", encoding="utf-8") as f:
            json.dump(vj, f, ensure_ascii=False, indent=2)
        os.replace(vj_path + ".novo", vj_path)
    except EL.ErroElementos as ex:
        for p in (os.path.join(pasta, EL.NOME + ".novo"),):
            if os.path.exists(p):
                os.remove(p)
        sys.exit(f"ERRO: {ex} Nada foi alterado.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    depois_pub = _retrato(pasta)
    mudou = [k for k in antes_pub if k != "versao.json" and depois_pub.get(k) != antes_pub[k]]
    if mudou or _retrato(extras_dir) != antes_priv:
        sys.exit(f"ATENÇÃO: arquivos da {versao} mudaram sem querer: {mudou or 'distribuição com extras'}")
    print(f"{EL.NOME} público acrescentado à {versao}: skins {', '.join(map(str, registro['skins']))}, "
          f"sha256 {registro['sha256'][:12]}… (versao.json anterior em versao.json.bak)")


def preparar_avulsos(novos, tamanho):
    """Pacotes dos arquivos avulsos com o minimapa `tamanho`.

    O tema continua montando o grande em saida\\; aqui saem cópias em saida\\avulsos\\ com o map.xml e as letras do
    tamanho escolhido, relidas e conferidas. Devolve (novos com os pacotes trocados, grande) — grande = {nome: bytes}
    do map.xml e das letras do tema, que a versão guarda para o instalador derivar os outros tamanhos."""
    cfg, dcfg = TEMA["minimapa_tamanhos"], TEMA["direcoes_minimapa"]
    pasta = os.path.join(SAIDA, "avulsos")
    os.makedirs(pasta, exist_ok=True)
    with Pck(novos["interfaces.pck"]) as i, Pck(novos["surfaces.pck"]) as s:
        grande = {"map.xml": i.read_name(cfg["arquivo"]), "minimapdir.tga": s.read_name(dcfg["arquivo"])}
        tam = gerar_tamanhos_minimapa(i, s)[tamanho]
        trocas = {"interfaces.pck": (i, cfg["arquivo"].lower(), tam["map.xml"]),
                  "surfaces.pck": (s, dcfg["arquivo"].lower(), tam["minimapdir.tga"])}
        r = dict(novos)
        for n, (base, nome, dados) in trocas.items():
            dst = os.path.join(pasta, n)
            gravar_com_trocas(dst, base, {nome: dados})
            with Pck(dst) as novo:
                if novo.read_name(nome) != dados or len(novo.entries) != len(base.entries):
                    raise OSError(f"{dst}: o minimapa {tamanho} não relê igual")
            r[n] = dst
    return r, grande


# depois da v1.2.0, as skins ficam só no instalador (sem elements.data público)
ULTIMA_COM_SKINS_PUBLICAS = (1, 2, 0)


def tem_skins_publicas(versao):
    """A versão leva o elements.data público (skins_publicas)? Só da v1.0.0 até a v1.2.0."""
    m = re.match(r"v(\d+)\.(\d+)\.(\d+)(-.+)?$", versao)
    if not m:
        return False
    chave = (tuple(int(x) for x in m.groups()[:3]), 0 if m.group(4) else 1)  # rótulo (beta) vem antes da versão
    return ((1, 0, 0), 1) <= chave <= (ULTIMA_COM_SKINS_PUBLICAS, 1)


def cmd_publicar(args):
    versao = args.versao
    if not RE_VERSAO.fullmatch(versao):
        sys.exit("Versão inválida. Use o formato vX.Y.Z ou vX.Y.Z-rotulo (ex.: v1.0.1 ou v1.1.0-beta).")
    pasta, extras_dir = pasta_versao(versao), pasta_extras(versao)
    for p in (pasta, extras_dir):
        if os.path.exists(p):
            sys.exit(f"A versão {versao} já existe ({p}); nada foi sobrescrito. Escolha outro número.")
    base_v = descricao_base()
    print(f"Conferindo a {base_v}...")
    conferir_base()
    novos = {n: os.path.join(SAIDA, n) for n in PACOTES_TEMA}
    for n, p in novos.items():
        if not os.path.isfile(p):
            sys.exit(f"Falta {p}. Rode 'empacotar' antes. Nada foi publicado.")
        validar_pck(p)
    try:
        el_info = EL.ler_info_saida(SAIDA)
        if el_info["assinatura"] != assinatura_elementos():
            raise EL.ErroElementos("saida\\elements.data foi montado com outra base ou outra receita "
                                   "(skins ou torres). Rode 'empacotar' de novo.")
        so_skins_dir = os.path.join(SAIDA, EL.PASTA_SO_SKINS)
        skins_info = None
        if tem_skins_publicas(versao):
            skins_info = EL.ler_info_saida(so_skins_dir)
            try:
                receita_publica = EL.SA.ler_receita(EL.SA.RECEITA_PUBLICA)
            except ValueError as ex:
                raise EL.ErroElementos(str(ex))
            if skins_info["base"]["md5"] != el_info["base"]["md5"] or skins_info.get("torres") \
                    or skins_info["assinatura"] != EL.assinatura(el_info["base"]["md5"], receita_publica):
                raise EL.ErroElementos(f"saida\\{EL.PASTA_SO_SKINS}\\{EL.NOME} não corresponde à base atual e ao "
                                       "skins_armas_public.json. Rode 'empacotar' de novo.")
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi publicado.")
    validar_arquivo(os.path.join(SAIDA, EL.NOME), EL.NOME)
    if skins_info is not None:
        validar_arquivo(os.path.join(so_skins_dir, EL.NOME), EL.NOME)
    if not args.sim:
        print(f"Publicar {versao} com os pacotes de {SAIDA}?")
        if input("O pacote foi testado e aprovado no jogo? [s/N] ").strip().lower() not in ("s", "sim", "y"):
            sys.exit("Cancelado.")
    tmp, tmp_extras = pasta + ".tmp", extras_dir + ".tmp"
    for p in (tmp, tmp_extras):
        if os.path.exists(p):
            shutil.rmtree(p)
    os.makedirs(tmp)
    os.makedirs(tmp_extras)
    meta = {"versao": versao, "data": agora(), "origem": base_v, "descricao": args.descricao or "",
            "pacotes": {}, "vinculados_a_origem": {}, "logo_cla": None, "efeitos": None}
    logo = logo_cla_configurado() if getattr(args, "logo_cla", False) else None
    sinc = os.path.join(SAIDA, "sincronizacao.json")
    if os.path.isfile(sinc):  # pacote montado com a camada do servidor
        with open(sinc, encoding="utf-8") as f:
            s = json.load(f)
        meta["servidor"] = {"origem": s["origem"], "assinatura": s["assinatura"], "novos": s["novos"],
                            "atlas": {k: v["novos"] for k, v in s["atlas"].items()},
                            "sobras_removidas": len(s["sobras_surfaces"]) + len(s["sobras_interfaces"]),
                            "sincronizado_em": s["data"]}
        if s.get("resumo"):
            meta["servidor"]["resumo"] = s["resumo"]
    gfx_json = os.path.join(SAIDA, "gfx.json")
    if not os.path.isfile(gfx_json):
        sys.exit(f"Falta {gfx_json}. Rode 'empacotar' antes. Nada foi publicado.")
    with open(gfx_json, encoding="utf-8") as f:
        gfx_info = json.load(f)
    if gfx_info.get("sha256") != sha256(novos["gfx.pck"]):
        sys.exit("saida\\gfx.pck não confere com saida\\gfx.json. Rode 'empacotar' de novo. Nada foi publicado.")
    meta["efeitos"] = gfx_info["efeitos"] if gfx_info["efeitos"].get("assinatura") else None
    avulsos = TEMA.get("minimapa_avulsos", "grande")
    if avulsos != "grande":  # avulsos com outro tamanho; o grande do tema fica guardado para o instalador
        print(f"Montando os avulsos com o minimapa {avulsos}...")
        novos, grande = preparar_avulsos(novos, avulsos)
        os.makedirs(os.path.join(tmp, "minimapa_grande"))
        meta["minimapa"] = {"avulsos": avulsos, "grande": {}}
        for nome, dados in grande.items():
            with open(os.path.join(tmp, "minimapa_grande", nome), "wb") as f:
                f.write(dados)
            meta["minimapa"]["grande"][nome] = {"tamanho": len(dados), "sha256": hashlib.sha256(dados).hexdigest()}
    try:
        for n in PACOTES:
            dst = os.path.join(tmp, n)
            if n in novos:
                src, esperado = novos[n], descrever_pacote(novos[n])
            else:
                src, esperado = pacote_base(n)
            if logo and n == "surfaces.pck":  # embute o logo só na cópia publicada (saida fica sem logo)
                import trocar_logo_cla as L
                print(f"  copiando {n}...", flush=True)
                shutil.copyfile(src, dst)
                if sha256(dst) != esperado["sha256"]:
                    raise OSError(f"cópia de {n} corrompida")
                icone, nome_icone, info = logo
                print(f"  embutindo o logo {info['imagem']} no clã {info['cla']}...")
                L.gravar_logo_em_pck(dst, icone, nome_icone)
                meta["logo_cla"] = info
                meta["pacotes"][n] = descrever_pacote(dst)
                continue
            igual = pacote_publicado_igual(n, esperado)
            if igual:
                try:
                    os.link(os.path.join(pasta_versao(igual), n), dst)  # mesmo conteúdo, sem ocupar espaço
                    meta["vinculados_a_origem"][n] = igual
                    print(f"  {n}: hardlink para {igual} (mesmo hash)")
                except OSError:
                    igual = None
            if not igual:
                print(f"  copiando {n}...", flush=True)
                shutil.copyfile(src, dst)
                if sha256(dst) != esperado["sha256"]:
                    raise OSError(f"cópia de {n} corrompida")
            meta["pacotes"][n] = esperado
            if os.path.getsize(dst) != esperado["tamanho"]:
                raise OSError(f"{n} com tamanho divergente")
        # elements.data só com as skins: público da v1.0.0 até a v1.2.0, registrado à parte dos pacotes;
        # depois, as skins ficam só no instalador
        if skins_info is not None:
            meta["skins_publicas"] = gravar_skins_publicas(os.path.join(so_skins_dir, EL.NOME),
                                                           os.path.join(tmp, EL.NOME), skins_info)
        # elements.data (base oficial + skins + anel), só na distribuição com extras:
        # hardlink se igual a uma versão já publicada
        n, dst = EL.NOME, os.path.join(tmp_extras, EL.NOME)
        esperado = {"tamanho": el_info["tamanho"], "sha256": el_info["sha256"]}
        igual = pacote_publicado_igual(n, esperado)
        if igual:
            try:
                os.link(caminho_arquivo_versao(igual, n), dst)
                print(f"  {n} (extras): hardlink para {igual} (mesmo hash)")
            except OSError:
                igual = None
        if not igual:
            print(f"  copiando {n}...", flush=True)
            shutil.copyfile(os.path.join(SAIDA, n), dst)
        if os.path.getsize(dst) != esperado["tamanho"] or sha256(dst) != esperado["sha256"]:
            raise OSError(f"cópia de {n} corrompida")
        el_esperado, el_igual = esperado, igual
        # pacote de apoio e soltos das torres (só com o anel), também só na distribuição com extras
        vinculados = {}
        for n, esperado in EL.arquivos_extras(el_info).items():
            dst = os.path.join(tmp_extras, n)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            igual = pacote_publicado_igual(n, esperado)
            if igual:
                try:
                    os.link(caminho_arquivo_versao(igual, n), dst)
                    vinculados[n] = igual
                    print(f"  {n} (extras): hardlink para {igual} (mesmo hash)")
                except OSError:
                    igual = None
            if not igual:
                print(f"  copiando {n} (extras)...", flush=True)
                shutil.copyfile(os.path.join(SAIDA, n), dst)
            if os.path.getsize(dst) != esperado["tamanho"] or sha256(dst) != esperado["sha256"]:
                raise OSError(f"cópia de {n} corrompida")
        with open(os.path.join(tmp_extras, "elementos.json"), "w", encoding="utf-8") as f:
            json.dump({"versao": versao, "data": meta["data"], **el_esperado, "vinculado_a": el_igual,
                       **({"vinculados": vinculados} if vinculados else {}),
                       "elementos": el_info}, f, ensure_ascii=False, indent=2)
        with open(os.path.join(tmp, "versao.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        os.replace(tmp_extras, extras_dir)
        try:
            os.replace(tmp, pasta)
        except OSError:
            shutil.rmtree(extras_dir, ignore_errors=True)
            raise
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(tmp_extras, ignore_errors=True)
        raise
    atualizar_versao_atual(versao)
    print(f"Versão {versao} publicada em {pasta}.")
    print(f"elements.data com extras em {extras_dir}." + (" Com o anel das torres (pacote de apoio e soltos)."
                                                     if el_info.get("torres") else ""))


def versoes_publicadas():
    dist = caminho("distribuicao")
    vs = []
    for n in os.listdir(dist) if os.path.isdir(dist) else []:
        m = RE_VERSAO.fullmatch(n)
        if m and os.path.isfile(os.path.join(dist, n, "versao.json")):
            # pré-lançamento antes da versão final de mesmo número
            a, b, c, rotulo = m.groups()
            vs.append(((int(a), int(b), int(c), 0 if rotulo else 1, rotulo or ""), n))
    return [n for _, n in sorted(vs)]


def proxima_versao(versao):
    a, b, c, rotulo = RE_VERSAO.fullmatch(versao).groups()
    return f"v{a}.{b}.{c}" if rotulo else f"v{a}.{b}.{int(c) + 1}"


def atualizar_versao_atual(versao):
    """Atualiza 'versao_atual' no tema.json sem reformatar o arquivo."""
    p = os.path.join(AQUI, "tema.json")
    with open(p, encoding="utf-8") as f:
        t = f.read()
    t2 = re.sub(r'("versao_atual"\s*:\s*")[^"]*(")', lambda m: m.group(1) + versao + m.group(2), t, count=1)
    if t2 != t:
        with open(p, "w", encoding="utf-8") as f:
            f.write(t2)
        TEMA["versao_atual"] = versao


def logo_da_versao(meta):
    return (meta.get("logo_cla") or {}).get("sha256_icone")


def cmd_verificar_servidor(args):
    """Veredito sobre uma atualização do servidor (verificador.py). Só lê a origem; código de saída 0/10/20/30/1."""
    import verificador as VF
    origem = args.origem or caminho("elements_oficial")
    try:
        r = VF.verificar(origem, sys.modules[__name__])
    except VF.ErroVerificacao as ex:
        print(f"ERRO: {ex}. Sem veredito; nada foi alterado.")
        sys.exit(1)
    VF.mostrar(r)
    print(f"\nRelatório: {VF.gravar(r)}")
    sys.exit(r["codigo"])


def cmd_sincronizar(args):
    """Puxa do servidor o que o tema não personaliza; publica só se não houver versão com a mesma
    assinatura do servidor e a mesma escolha de logo do clã."""
    origem = args.origem or caminho("origem_servidor")
    if jogo_aberto():
        sys.exit("O jogo (ElementClient.exe) está aberto. Feche o jogo e rode de novo. Nada foi feito.")
    publicadas = versoes_publicadas()
    if not publicadas:
        sys.exit("Nenhuma versão publicada em distribuicao. Rode 'versionar' antes.")
    logo_pedido = logo_cla_configurado()[2]["sha256_icone"] if args.logo_cla else None
    print(f"Origem do servidor: {origem}")
    print("Logo do clã: " + (f"com {nome_logo()}" if args.logo_cla else "emblema do servidor (sem --logo-cla)"))
    conferir_base()
    ef_ass = carregar_efeitos()[0].assinatura()
    print(f"Efeitos do gfx.pck: assinatura {(ef_ass or '-')[:16]}")
    el_rel = atualizar_base_elementos(origem)
    apoio_rel = atualizar_base_apoio(origem)
    try:
        el_ass = assinatura_elementos()
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi feito.")
    print(f"elements.data: assinatura {el_ass[:16]}")
    m = Montagem(origem)
    try:
        ass = m.camada_servidor()
    except BaseException:
        m.fechar()
        raise
    achada = None
    for v in reversed(publicadas):
        meta = ler_versao(v)
        if ((meta.get("servidor") or {}).get("assinatura") == ass and logo_da_versao(meta) == logo_pedido
                and (meta.get("efeitos") or {}).get("assinatura") == ef_ass
                and (meta.get("elementos") or {}).get("assinatura") == el_ass):
            achada = v
            break
    if achada:
        m.fechar()
        conferir_origem_intacta(m.carimbos)
        print(f"\nNada mudou: {achada} já tem este conteúdo do servidor, esta escolha de logo, estes efeitos "
              f"e este elements.data. Instalando {achada}...")
        instalar_versao(achada)
        reaplicar_logo(args.logo_cla)
        print(f"\n=== Sincronização: sem mudanças. Instalada {achada}. ===")
        print(f"  elements.data: {el_rel}")
        if apoio_rel:
            print(f"  torres: {apoio_rel}")
        return
    nova = proxima_versao(publicadas[-1])
    print(f"\nNenhuma versão com este conteúdo do servidor, esta escolha de logo, estes efeitos e este "
          f"elements.data: montando {nova}...")
    rel = empacotar(montagem=m)
    atlas_txt = ", ".join(f"{k} +{v['novos']}" for k, v in rel["atlas"].items())
    pa = argparse.Namespace(versao=nova, sim=True, logo_cla=args.logo_cla,
                            descricao=f"Sincronização com o servidor ({origem}): {rel['novos']} arquivos novos; "
                                      f"ícones: {atlas_txt or 'nenhum'}; sobras removidas: "
                                      f"{len(rel['sobras_surfaces']) + len(rel['sobras_interfaces'])}"
                                      + ("; logo do clã embutido." if args.logo_cla else "."))
    cmd_publicar(pa)
    meta_nova = instalar_versao(nova)
    reaplicar_logo(args.logo_cla)
    print("\n=== Sincronização concluída ===")
    print(f"  origem: {origem}")
    print(f"  arquivos novos do servidor: {rel['novos']}")
    for k, v in rel["atlas"].items():
        print(f"  iconlist_{k}: +{v['novos']} ({v['modo']})")
    print(f"  sobras removidas: surfaces {len(rel['sobras_surfaces'])}, interfaces {len(rel['sobras_interfaces'])}")
    g = rel.get("gfx") or {}
    print(f"  gfx.pck: {g.get('efeitos', {}).get('arquivos', 0)} efeitos "
          f"({'reaproveitado' if g.get('reaproveitado') else 'montado'})"
          + (f"; avisos: {len(g['avisos'])}" if g.get("avisos") else ""))
    print(f"  elements.data: {el_rel}")
    eli = meta_nova.get("elementos") or {}
    skins = ", ".join(f"{s['alvo']}→{s['origem']}" for s in eli.get("skins", [])) or "nenhuma"
    vinc = (meta_nova.get("vinculados_a_origem") or {}).get(EL.NOME)
    print(f"  elements.data publicado: skins {skins}; " + (f"reaproveitado da {vinc}" if vinc else "arquivo novo"))
    if eli.get("torres"):
        t = eli["torres"]
        print(f"  torres: {len(t['torres'])} com anel (variante {t.get('variante', 'linha')}); {apoio_rel}; "
              f"pacote de apoio e {len(t['soltos'])} soltos na distribuição com extras")
    for x in EL.extras_registrados():
        if eli.get(x.chave):
            print(f"  {x.descrever(eli[x.chave])} (no pacote de apoio da distribuição com extras)")
    print(f"  publicada e instalada: {nova}" + (" (com logo do clã)" if args.logo_cla else ""))
    print(f"  prévias: {SAIDA}\\previa_mapas.jpg, previa_icones_novos.png")


def atualizar_base_elementos(origem):
    """Sincronizar: se o data\\elements.data da origem for diferente da base do tema, reimporta. Devolve o resumo."""
    src = os.path.join(origem, EL.DESTINO_JOGO)
    try:
        base = EL.conferir_base()
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi feito.")
    if not os.path.isfile(src):
        msg = f"a origem não tem {EL.DESTINO_JOGO}; base mantida (md5 {base['md5'][:12]}…)"
        print(f"Aviso: {msg}")
        return msg
    if os.path.getsize(src) == base["tamanho"] and EL.hashes(src)[2] == base["sha256"]:
        msg = f"base oficial igual à do servidor (md5 {base['md5'][:12]}…)"
        print(f"elements.data: {msg}")
        return msg
    print("elements.data do servidor mudou: atualizando a base do tema...")
    try:
        novo, _ = EL.importar(origem)
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi feito.")
    msg = f"base oficial atualizada: md5 {base['md5'][:12]}… → {novo['md5'][:12]}…"
    print(f"  {msg}")
    return msg


def atualizar_base_apoio(origem):
    """Sincronizar, com a receita das torres ativa: atualiza a cópia oficial do pacote de apoio se a da origem
    for diferente. Aborta se a origem não tiver o pacote. Devolve o resumo, ou None com a receita inativa."""
    try:
        r = EL.ler_receita_torres()
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi feito.")
    if r is None:
        return None
    nome = r["pacote_apoio"]
    src = os.path.join(origem, nome)
    if not os.path.isfile(src):
        sys.exit(f"ERRO: a receita das torres está ativa e a origem não tem o pacote de apoio {src}. Nada foi feito.")
    antes = EL.ler_apoio_json()
    try:
        meta, mudou = EL.importar_apoio(origem, nome)
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex} Nada foi feito.")
    if mudou:
        msg = (f"pacote de apoio {nome} atualizado: sha256 {((antes or {}).get('sha256') or '-')[:12]}… → "
               f"{meta['sha256'][:12]}…")
    else:
        msg = f"pacote de apoio {nome} igual ao do servidor (sha256 {meta['sha256'][:12]}…)"
    print(f"Torres: {msg}")
    return msg


# ================================================================ referências no layout

def referencias_layout():
    """Conjunto de caminhos de textura citados nos XML/DTF do interfaces.pck (minúsculo, sem 'surfaces\\')."""
    refs = set()
    with Pck(caminho("interfaces_pck")) as p:
        for e in p.entries:
            n = p.name(e)
            if not n.endswith((".xml", ".dtf")):
                continue
            d = p.read(e)
            texto = None
            for enc in ("utf-16", "gbk"):
                try:
                    texto = d.decode(enc)
                    if "<" in texto or '"' in texto:
                        break
                except UnicodeDecodeError:
                    texto = None
            if not texto:
                continue
            for m in re.findall(r'"([^"<>]+\.(?:tga|png|dds|jpg|bmp))"', texto, re.I):
                refs.add(m.lower().lstrip("\\"))
    return refs


# ================================================================ verificar

def verificar_manifesto(base, verbose=True):
    """Lista de divergências (vazia = ok). Avisos não bloqueiam."""
    divergencias, avisos = [], []
    refs = referencias_layout()
    vistos = set()
    for s in SLOTS:
        if "arte_de" in s and s["arte_de"] not in SLOT:
            divergencias.append(f"{s['id']}: arte_de aponta para slot inexistente '{s['arte_de']}'")
        for a in s["alvos"]:
            for c in a.get("cobrir", []):
                if "ia" in c:
                    if c["ia"]["slot"] not in SLOT:
                        divergencias.append(f"{s['id']}: cobertura por IA aponta para slot inexistente '{c['ia']['slot']}'")
                    rx0, ry0, rx1, ry1 = c["ia"]["recorte"]
                    x0, y0, x1, y1 = c["ret"]
                    if not (rx0 <= x0 and ry0 <= y0 and x1 <= rx1 and y1 <= ry1):
                        divergencias.append(f"{s['id']}: {a['caminho']}: ret {c['ret']} fora do recorte {c['ia']['recorte']}")
                    continue
                pk = base.base if c.get("fonte_pacote") == "base" and hasattr(base, "base") else base
                if pk.find(c["fonte"].lower()) is None:
                    divergencias.append(f"{s['id']}: fonte de cobertura {c['fonte']} não existe no pacote base")
            nome = a["caminho"].lower()
            if nome in vistos:
                divergencias.append(f"{s['id']}: alvo repetido {a['caminho']}")
            vistos.add(nome)
            e = base.find(nome)
            if e is None:
                divergencias.append(f"{s['id']}: {a['caminho']} não existe no pacote base")
                continue
            data = base.read(e)
            try:
                im = abrir_imagem(data)
            except Exception as ex:
                divergencias.append(f"{s['id']}: {a['caminho']} não decodifica ({ex})")
                continue
            if im.size != (a["largura"], a["altura"]):
                divergencias.append(f"{s['id']}: {a['caminho']} tamanho real {im.size[0]}x{im.size[1]}, "
                                    f"manifesto {a['largura']}x{a['altura']}")
            fmt = {"JPEG": "jpg", "TGA": "tga", "PNG": "png", "DDS": "dds"}.get(im.format, im.format)
            if fmt != a["formato"]:
                divergencias.append(f"{s['id']}: {a['caminho']} formato real {fmt}, manifesto {a['formato']}")
            alpha_real = tem_transparencia(im)
            if alpha_real != a["alpha"]:
                divergencias.append(f"{s['id']}: {a['caminho']} alpha real {alpha_real}, manifesto {a['alpha']}")
            if fmt == "tga":
                tipo, bpp, _ = info_tga(data)
                if tipo not in (2, 10):
                    divergencias.append(f"{s['id']}: {a['caminho']} TGA tipo {tipo} não suportado")
            ref = a.get("referencia", s.get("referencia", "layout"))
            if ref == "layout" and nome.split("\\", 1)[1] not in refs:
                avisos.append(f"{s['id']}: {a['caminho']} não é citado por nenhum XML do layout")
    if verbose:
        for d in divergencias:
            print("  DIVERGÊNCIA:", d)
        for w in avisos:
            print("  aviso:", w)
    return divergencias


def cmd_verificar(args):
    conferir_base()
    n = sum(len(s["alvos"]) for s in SLOTS)
    if args.origem:
        m = Montagem(args.origem)
        try:
            m.camada_servidor()
            print(f"Manifesto: {len(SLOTS)} slots, {n} alvos. Base: {caminho('base_pck')} + servidor")
            div = verificar_manifesto(m.surf)
        finally:
            m.fechar()
        if div:
            sys.exit(f"{len(div)} divergência(s).")
        print("Manifesto OK contra a base combinada com o servidor.")
        return
    with Pck(caminho("base_pck")) as base:
        print(f"Manifesto: {len(SLOTS)} slots, {n} alvos. Base: {caminho('base_pck')}")
        div = verificar_manifesto(base)
    if div:
        sys.exit(f"{len(div)} divergência(s).")
    print("Manifesto OK: todos os alvos existem e batem em tamanho, formato e alpha.")


# ================================================================ imagem: ajustes

def cobrir(im, w, h):
    """Escala para cobrir w x h e recorta centralizado."""
    s = max(w / im.width, h / im.height)
    nw, nh = max(w, round(im.width * s)), max(h, round(im.height * s))
    im = im.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - w) // 2, (nh - h) // 2
    return im.crop((x, y, x + w, y + h))


def remover_chroma(im):
    """Remove fundo verde #00FF00 (o tema não usa verde) e tira o reflexo verde das bordas."""
    rgba = np.asarray(im.convert("RGBA")).astype(float)
    r, g, b = rgba[..., 0], rgba[..., 1], rgba[..., 2]
    verde = g - np.maximum(r, b)          # quão "verde" é o pixel
    alpha = np.clip(1 - (verde - 40) / 80, 0, 1)  # >120 = fundo, <40 = sujeito
    alpha = alpha * (rgba[..., 3] / 255)
    g2 = np.minimum(g, np.maximum(r, b))  # despill
    out = np.dstack([r, g2, b, alpha * 255]).astype("uint8")
    img = Image.fromarray(out, "RGBA")
    # limpa respingos isolados no alpha
    a = img.getchannel("A").filter(ImageFilter.MedianFilter(3))
    img.putalpha(a)
    return img


def remover_fundo_claro(im):
    """Alternativa (do trocar_logo_cla.py): remove fundo branco/cinza claro."""
    px = np.asarray(im.convert("RGBA")).astype(int)
    if (px[..., 3] < 250).any():
        return im.convert("RGBA")
    rgb = px[..., :3]
    sat = rgb.max(2) - rgb.min(2)
    bg = (sat < 28) & (rgb.min(2) > 150)
    mask = Image.fromarray(((~bg) * 255).astype("uint8")).filter(ImageFilter.MedianFilter(5))
    alpha = (np.asarray(mask) > 127) * 255
    return Image.fromarray(np.dstack([rgb, alpha]).astype("uint8"), "RGBA")


def recortar_sujeito(im):
    bbox = im.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox()
    if not bbox:
        raise ValueError("a arte ficou vazia depois de remover o fundo")
    return im.crop(bbox)


def reduzir_premultiplicado(im, size):
    """Redimensiona RGBA sem o fundo transparente 'vazar' nas bordas."""
    p = np.asarray(im.convert("RGBA")).astype(float)
    a = p[..., 3:] / 255
    pre = Image.fromarray(np.dstack([p[..., :3] * a, p[..., 3:]]).astype("uint8"), "RGBA")
    r = np.asarray(pre.resize(size, Image.LANCZOS)).astype(float)
    A = r[..., 3:] / 255
    rgb = np.where(A > 0, r[..., :3] / np.maximum(A, 1e-6), 0)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), r[..., 3:]]).astype("uint8"), "RGBA")


def conter_em(sujeito, w, h, alinhar="centro"):
    s = min(w / sujeito.width, h / sujeito.height)
    nw, nh = max(1, round(sujeito.width * s)), max(1, round(sujeito.height * s))
    pequeno = reduzir_premultiplicado(sujeito, (nw, nh))
    tela = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = h - nh if alinhar == "base" else (h - nh) // 2
    tela.alpha_composite(pequeno, ((w - nw) // 2, y))
    return tela


def cinza(im):
    rgb = ImageOps.grayscale(im.convert("RGB")).point(lambda v: int(40 + v * 0.6))
    out = Image.merge("RGBA", (rgb, rgb, rgb, im.getchannel("A")))
    return out


def brilho(im, fator, raio):
    """Halo vermelho em volta do ícone (animação do chi)."""
    a = im.getchannel("A").filter(ImageFilter.GaussianBlur(raio))
    a = a.point(lambda v: int(min(255, v * fator)))
    halo = Image.new("RGBA", im.size, (255, 40, 20, 0))
    halo.putalpha(a)
    halo.alpha_composite(im)
    return halo


def mascara_janela(orig, regiao):
    """Máscara da 'janela' de um quadro: pixels não neutros/escuros dentro da região,
    preenchidos linha a linha entre o primeiro e o último pixel da janela."""
    x0, y0, x1, y1 = regiao
    px = np.asarray(orig.convert("RGBA")).astype(int)
    rgb = px[..., :3]
    sat = rgb.max(2) - rgb.min(2)
    lum = rgb.mean(2)
    janela = ((sat > 30) | (lum > 110)) & (px[..., 3] > 200)
    m = np.zeros(janela.shape, bool)
    for y in range(y0, y1):
        xs = np.nonzero(janela[y, x0:x1])[0]
        if len(xs) >= 2:
            m[y, x0 + xs[0]:x0 + xs[-1] + 1] = True
    img = Image.fromarray((m * 255).astype("uint8")).filter(ImageFilter.MaxFilter(3))
    return img.filter(ImageFilter.GaussianBlur(0.8))


def preparar_fonte(arte, slot):
    """RGBA da arte aprovada, com fundo removido quando o slot é 'chroma'."""
    im = arte.convert("RGBA")
    if slot.get("fundo") == "chroma":
        im = remover_chroma(im)
    elif slot.get("fundo") == "claro":
        im = remover_fundo_claro(im)
    return im


def ajustar(arte, slot, alvo, original, base=None):
    """Devolve a imagem RGBA final no tamanho exato do alvo."""
    w, h = alvo["largura"], alvo["altura"]
    modo = alvo["ajuste"]
    if modo == "editar":  # a arte é só o emblema; a base é a textura original
        out = editar_original(original, alvo, arte, base)
        if out.size != (w, h):
            raise ValueError(f"tamanho final {out.size} diferente de {w}x{h}")
        return out
    fonte = preparar_fonte(arte, slot)
    if alvo.get("recorte"):  # [x0, y0, x1, y1] em fração da arte, aplicado antes do ajuste
        fx0, fy0, fx1, fy1 = alvo["recorte"]
        W0, H0 = fonte.size
        fonte = fonte.crop((round(fx0 * W0), round(fy0 * H0), round(fx1 * W0), round(fy1 * H0)))
    if modo == "cobrir":
        out = cobrir(fonte.convert("RGB"), w, h).convert("RGBA")
    elif modo == "mascara":
        out = cobrir(fonte, w, h)
        a = np.minimum(np.asarray(out.getchannel("A")), np.asarray(original.convert("RGBA").getchannel("A")))
        out.putalpha(Image.fromarray(a.astype("uint8")))
    elif modo == "conter":
        reg = alvo.get("regiao", "tudo")
        if reg == "auto":
            reg = original.convert("RGBA").getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
        elif reg == "tudo":
            reg = (0, 0, w, h)
        rx0, ry0, rx1, ry1 = reg
        if alvo.get("cinza"):
            fonte = cinza(fonte)
        peca = conter_em(recortar_sujeito(fonte), rx1 - rx0, ry1 - ry0, alvo.get("alinhar", "centro"))
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.alpha_composite(peca, (rx0, ry0))
    elif modo == "quadros":
        n, margem = alvo["quadros"], alvo.get("margem", 4)
        lado = w  # quadros quadrados empilhados na vertical
        util = max(4, round((lado - 2 * margem) * alvo.get("escala_desenho", 1.0)))
        sujeito = recortar_sujeito(fonte)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        for i in range(n):
            base = conter_em(sujeito, util, util)
            q = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
            q.alpha_composite(base, ((lado - util) // 2, (lado - util) // 2))
            fase = float(0.5 - 0.5 * np.cos(2 * np.pi * i / n))  # pulso do halo
            q = brilho(q, 1.0 + 1.5 * fase, 2 + 2 * fase)
            out.alpha_composite(q, (0, i * lado))
    elif modo == "janela":
        orig = original.convert("RGBA")
        m = mascara_janela(orig, alvo["regiao"])
        if alvo.get("fundo_preto"):  # a arte antiga da janela não aparece nas bordas suaves da máscara
            preto = Image.new("RGBA", orig.size, (0, 0, 0, 255))
            preto.putalpha(orig.getchannel("A"))
            orig = Image.composite(preto, orig, m.point(lambda v: 255 if v > 180 else 0))
        # encaixa a arte na área realmente visível da janela, não na região declarada
        x0, y0, x1, y1 = m.point(lambda v: 255 if v > 128 else 0).getbbox() or alvo["regiao"]
        pedaco = cobrir(fonte.convert("RGB"), x1 - x0, y1 - y0)
        camada = Image.new("RGB", (w, h))
        camada.paste(pedaco, (x0, y0))
        rgb = Image.composite(camada, orig.convert("RGB"), m)
        out = rgb.convert("RGBA")
        out.putalpha(orig.getchannel("A"))
    else:
        raise ValueError(f"ajuste desconhecido: {modo}")
    if out.size != (w, h):
        raise ValueError(f"tamanho final {out.size} diferente de {w}x{h}")
    if not alvo["alpha"]:
        out.putalpha(255)
    return out


# ================================================================ faixa do cupom

def aplicar_cupom(im, cfg=None):
    cfg = cfg or TEMA["cupom"]
    im = im.convert("RGBA")
    w, h = im.size
    fh = max(16, round(h * cfg["altura_rel"]))
    base_rel = cfg.get("base_rel_por_tamanho", {}).get(f"{w}x{h}", cfg["base_rel"])
    y1 = h - round(h * base_rel)
    y0 = y1 - fh
    linha = max(2, round(h * cfg["linha_px_rel"]))
    camada = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    d.rectangle((0, y0, w, y1), fill=tuple(cfg["cor_fundo"]) + (cfg["opacidade_fundo"],))
    d.rectangle((0, y0 - linha, w, y0 - 1), fill=tuple(cfg["cor_linha"]) + (255,))
    im = Image.alpha_composite(im, camada)
    d = ImageDraw.Draw(im)
    tam = round(fh * cfg["texto_rel"])
    try:
        fonte = ImageFont.truetype(cfg["fonte"], tam)
    except OSError:
        fonte = ImageFont.truetype("arialbd.ttf", tam)
    contorno = max(2, tam // 14)
    d.text((w / 2, (y0 + y1) / 2), cfg["texto"], font=fonte, anchor="mm",
           fill=tuple(cfg["cor_texto"]), stroke_width=contorno, stroke_fill=tuple(cfg["cor_contorno"]))
    return im


# ================================================================ selo do clã (mapas)

def _fonte_ttf(caminho_fonte, tam):
    try:
        return ImageFont.truetype(caminho_fonte, tam)
    except OSError:
        return ImageFont.truetype("arialbd.ttf", tam)


def desenhar_selo(emblema, escala=1.0, cfg=None):
    """Camada RGBA justa com o emblema à esquerda e as linhas de texto à direita (texto exato do tema.json)."""
    cfg = cfg or TEMA["selo"]
    ep = max(8, round(cfg["emblema_px"] * escala))
    esp = max(2, round(cfg["espaco_px"] * escala))
    cont_cor = tuple(cfg["cor_contorno"])
    # mede as linhas
    blocos = []
    for ln in cfg["linhas"]:
        if ln.get("traco"):
            blocos.append(("traco", ln, max(1, round(ln.get("espessura", 1) * escala)), 0))
            continue
        f = _fonte_ttf(ln["fonte"], max(6, round(ln["tamanho"] * escala)))
        sw = round(ln.get("contorno", 0) * max(escala, 0.5))
        x0, y0, x1, y1 = f.getbbox(ln["texto"], stroke_width=sw)
        blocos.append(("texto", ln, (f, sw, x0, y0, x1, y1), x1 - x0))
    larg_txt = max(b[3] for b in blocos)
    gap = max(1, round(3 * escala))
    alturas = [b[2] if b[0] == "traco" else (b[2][5] - b[2][3]) for b in blocos]
    alt_txt = sum(alturas) + gap * (len(blocos) - 1)
    W = ep + esp + larg_txt + 2
    H = max(ep, alt_txt) + 2
    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    em = conter_em(recortar_sujeito(remover_chroma(emblema)), ep, ep)
    camada.alpha_composite(em, (0, (H - ep) // 2))
    d = ImageDraw.Draw(camada)
    x = ep + esp
    y = (H - alt_txt) // 2
    for (tipo, ln, info, larg), h in zip(blocos, alturas):
        if tipo == "traco":
            d.rectangle((x, y, x + larg_txt - 1, y + info - 1), fill=tuple(ln["cor"]) + (255,))
        else:
            f, sw, bx0, by0, _bx1, _by1 = info
            d.text((x - bx0, y - by0), ln["texto"], font=f, fill=tuple(ln["cor"]),
                   stroke_width=sw, stroke_fill=cont_cor)
        y += h + gap
    return camada


def cobrir_area(im, ret, fonte_img, cfg=None, transicao=None):
    """Cobre o retângulo com o mesmo trecho de uma textura irmã (sem logo), com o brilho ajustado
    pela vizinhança e transição suave só por FORA do retângulo (o núcleo fica 100% coberto)."""
    cfg = cfg or TEMA["selo"]
    t = cfg["transicao_px"] if transicao is None else transicao
    anel = cfg["anel_cor_px"]
    W, H = im.size
    x0, y0, x1, y1 = ret
    X0, Y0 = max(0, x0 - t), max(0, y0 - t)
    X1, Y1 = min(W, x1 + t, fonte_img.width), min(H, y1 + t, fonte_img.height)
    alvo = np.asarray(im.convert("RGB")).astype(float)
    fonte = np.asarray(fonte_img.convert("RGB")).astype(float)
    # ajuste de cor: média do anel em volta da área de transição (destino vs fonte)
    m_ext = np.zeros((H, W), bool)
    m_ext[max(0, Y0 - anel):min(H, Y1 + anel), max(0, X0 - anel):min(W, X1 + anel)] = True
    m_ext[Y0:Y1, X0:X1] = False
    m_ext[:, min(W, fonte.shape[1]):] = False
    m_ext[min(H, fonte.shape[0]):, :] = False
    hh, ww = min(H, fonte.shape[0]), min(W, fonte.shape[1])
    delta = (alvo[:hh, :ww][m_ext[:hh, :ww]].mean(0) - fonte[:hh, :ww][m_ext[:hh, :ww]].mean(0)) \
        if m_ext.any() else np.zeros(3)
    remendo = np.clip(fonte[Y0:Y1, X0:X1] + delta, 0, 255).astype("uint8")
    mascara = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mascara).rectangle((x0 - t // 2, y0 - t // 2, x1 + t // 2 - 1, y1 + t // 2 - 1), fill=255)
    mascara = mascara.filter(ImageFilter.GaussianBlur(max(1, t / 3)))
    ImageDraw.Draw(mascara).rectangle((x0, y0, x1 - 1, y1 - 1), fill=255)  # núcleo opaco
    limite = Image.new("L", (W, H), 0)
    ImageDraw.Draw(limite).rectangle((X0, Y0, X1 - 1, Y1 - 1), fill=255)
    mascara = Image.fromarray(np.minimum(np.asarray(mascara), np.asarray(limite)))  # nada muda fora da área
    camada = im.convert("RGB").copy()
    camada.paste(Image.fromarray(remendo, "RGB"), (X0, Y0))
    rgb = Image.composite(camada, im.convert("RGB"), mascara)
    out = rgb.convert("RGBA")
    out.putalpha(im.convert("RGBA").getchannel("A"))
    return out, (X0, Y0, X1, Y1)


PASTA_COBERTURAS = os.path.join(AQUI, "mapas", "coberturas")


def _sha_recorte(im, recorte):
    return hashlib.sha256(im.convert("RGBA").crop(tuple(recorte)).tobytes()).hexdigest()


def fonte_cobertura_ia(original, cfg_ia, caminho_alvo, ret=None, faixa=24):
    """Textura do tamanho do original com a arte aprovada do slot de cobertura colada no recorte, ou None
    (com aviso) quando a arte não foi aprovada ou o recorte do servidor mudou desde a extração.
    Com ret, o brilho/cor do remendo é igualado ao do original numa faixa em volta de ret (dentro do recorte),
    onde a IA só repetiu o mapa: assim a borda da cobertura não aparece."""
    slot, recorte = cfg_ia["slot"], cfg_ia["recorte"]
    reg = os.path.join(PASTA_COBERTURAS, f"{slot}_origem.json")
    if not os.path.isfile(reg):
        print(f"  aviso: {caminho_alvo}: cobertura {slot} sem recorte extraído "
              f"(rode: python tema_yakuza.py mapas recorte-cobertura {slot}); logo não coberto")
        return None
    with open(reg, encoding="utf-8") as f:
        esperado = json.load(f)["alvos"].get(caminho_alvo.lower())
    if esperado != _sha_recorte(original, recorte):
        print(f"  aviso: {caminho_alvo}: o mapa do servidor mudou no recorte da cobertura {slot}; extraia o recorte, "
              "gere e aprove a cobertura de novo. Logo não coberto")
        return None
    arte = arte_do_slot(SLOT[slot]) if slot in SLOT else None
    if not arte:
        print(f"  aviso: {caminho_alvo}: cobertura {slot} sem arte aprovada; logo não coberto (pendente)")
        return None
    x0, y0, x1, y1 = recorte
    remendo = Image.open(arte).convert("RGBA").resize((x1 - x0, y1 - y0), Image.LANCZOS)
    if ret is not None:
        o = np.asarray(original.convert("RGB").crop(tuple(recorte))).astype(float)
        r = np.asarray(remendo.convert("RGB")).astype(float)
        banda = np.zeros(o.shape[:2], bool)
        a0, b0, a1, b1 = ret[0] - x0, ret[1] - y0, ret[2] - x0, ret[3] - y0
        banda[max(0, b0 - faixa):b1 + faixa, max(0, a0 - faixa):a1 + faixa] = True
        banda[max(0, b0):b1, max(0, a0):a1] = False
        if banda.any():
            delta = o[banda].mean(0) - r[banda].mean(0)
            r = np.clip(r + delta, 0, 255).astype("uint8")
            remendo = Image.fromarray(r, "RGB").convert("RGBA")
    cheia = original.convert("RGBA").copy()
    cheia.paste(remendo, (x0, y0))
    return cheia


def coberturas_ia():
    """{slot: [(caminho do alvo, recorte)]} das coberturas por IA declaradas nos alvos 'editar'."""
    res = {}
    for s in SLOTS:
        for a in s["alvos"]:
            for c in a.get("cobrir", []):
                if "ia" in c:
                    res.setdefault(c["ia"]["slot"], []).append((a["caminho"], c["ia"]["recorte"]))
    return res


def extrair_recorte_cobertura(slot, origem):
    """Salva o recorte do mapa do servidor (ampliado ao tamanho de geração) como referência da cobertura
    e registra o hash do recorte de cada alvo. A origem só é lida."""
    alvos = coberturas_ia().get(slot)
    if not alvos:
        sys.exit(f"Nenhum alvo usa a cobertura '{slot}' no slots.json")
    os.makedirs(PASTA_COBERTURAS, exist_ok=True)
    w, h = (int(v) for v in SLOT[slot]["tamanho_geracao"].split("x"))
    hashes = {}
    with Pck(os.path.join(origem, "surfaces.pck")) as srv:
        for i, (cam, recorte) in enumerate(alvos):
            im = abrir_imagem(srv.read_name(cam)).convert("RGBA")
            hashes[cam.lower()] = _sha_recorte(im, recorte)
            if i == 0:
                ref = im.crop(tuple(recorte)).convert("RGB").resize((w, h), Image.LANCZOS)
                os.makedirs(PJ.COBERTURAS, exist_ok=True)
                ref.save(os.path.join(PJ.COBERTURAS, f"{slot}_origem.png"))
    with open(os.path.join(PASTA_COBERTURAS, f"{slot}_origem.json"), "w", encoding="utf-8") as f:
        json.dump({"slot": slot, "origem": origem, "alvos": hashes,
                   "extraido_em": datetime.datetime.now().isoformat(timespec="seconds")}, f, ensure_ascii=False, indent=1)
    print(f"Recorte de {slot}: mapas\\coberturas\\{slot}_origem.png ({len(hashes)} alvo(s))")


def editar_original(original, alvo, emblema, base):
    """Modo 'editar': parte da textura original, cobre os retângulos e desenha o selo.
    Confere que nada fora das áreas editadas mudou."""
    im = original.convert("RGBA")
    areas = []
    for c in alvo.get("cobrir", []):
        if "ia" in c:
            fonte_img = fonte_cobertura_ia(original, c["ia"], alvo["caminho"], c["ret"])
            if fonte_img is None:
                continue
        else:
            # "fonte_pacote": "base" lê a textura irmã do pacote base, não da mescla com o servidor
            pk = base.base if c.get("fonte_pacote") == "base" and hasattr(base, "base") else base
            fonte_img = abrir_imagem(pk.read_name(c["fonte"])).convert("RGBA")
        im, area = cobrir_area(im, c["ret"], fonte_img, transicao=c.get("transicao"))
        areas.append(area)
    if alvo.get("selo"):
        s = alvo["selo"]
        camada = desenhar_selo(emblema, s.get("escala", 1.0))
        cx, cy = s["centro"]
        px, py = round(cx - camada.width / 2), round(cy - camada.height / 2)
        if px < 0 or py < 0 or px + camada.width > im.width or py + camada.height > im.height:
            raise ValueError(f"{alvo['caminho']}: selo sai da imagem")
        im.alpha_composite(camada, (px, py))
        areas.append((px, py, px + camada.width, py + camada.height))
    # "mapa intacto": fora das áreas, pixels idênticos ao original
    fora = np.ones((im.height, im.width), bool)
    for (a0, b0, a1, b1) in areas:
        fora[b0:b1, a0:a1] = False
    if not np.array_equal(np.asarray(im)[fora], np.asarray(original.convert("RGBA"))[fora]):
        raise ValueError(f"{alvo['caminho']}: pixels fora das áreas editadas mudaram")
    return im


# ================================================================ layouts (interfaces.pck)

def decodificar_xml(dados):
    """(texto, codificação, bom) preservando exatamente como o arquivo foi gravado."""
    for bom, enc in ((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"), (b"\xef\xbb\xbf", "utf-8")):
        if dados.startswith(bom):
            return dados[len(bom):].decode(enc), enc, bom
    for enc in ("utf-8", "gbk"):
        try:
            return dados.decode(enc), enc, b""
        except UnicodeDecodeError:
            pass
    raise ValueError("codificação desconhecida")


_RE_TEXT = re.compile(r"<Text\b[^>]*?/?>", re.S)


def _definir_attr(tag, nome, valor):
    pad = re.compile(r'(?<![A-Za-z])' + nome + r'="[^"]*"')
    if pad.search(tag):
        return pad.sub(f'{nome}="{valor}"', tag, count=1)
    fim = "/>" if tag.endswith("/>") else ">"
    return tag[: -len(fim)].rstrip() + f' {nome}="{valor}"' + fim


def aplicar_regra_texto(texto, regra):
    """Troca a cor (e liga o contorno) de cada <Text> cuja Color casa com a regra. Devolve (texto, n)."""
    cor_de = re.compile(r'(?<![A-Za-z])Color="' + re.escape(regra["cor_de"]) + '"')
    n = 0

    def troca(m):
        nonlocal n
        tag = m.group(0)
        if not cor_de.search(tag):
            return tag
        n += 1
        tag = _definir_attr(tag, "Color", regra["cor_para"])
        if regra.get("contorno"):
            tag = _definir_attr(tag, "Outline", "1")
            tag = _definir_attr(tag, "OutlineColor", regra["contorno"])
        return tag

    return _RE_TEXT.sub(troca, texto), n


def remover_controle(texto, nome_controle):
    """Remove o controle inteiro (<TIPO Name="..."> ... </TIPO> ou autofechado), com o recuo e a quebra
    de linha. Devolve (texto, n)."""
    pad = re.compile(r'[ \t]*<(\w+)\s+Name="' + re.escape(nome_controle) + r'"(?:[^>]*?/>|[^>]*>.*?</\1\s*>)'
                     r'[ \t]*(?:\r?\n)?', re.S)
    return pad.subn("", texto)


ATRIBUTOS_AJUSTAVEIS = ("x", "y", "Width", "Height")


def _abertura_controle(nome_controle):
    return re.compile(r'<(\w+)\s+Name="' + re.escape(nome_controle) + r'"[^>]*?/?>', re.S)


def remendar_colunas(im, r, onde):
    """Cobre as colunas [x0, x1) com as colunas a partir de 'de' (mesmas linhas), com transição linear de 'suave'
    pixels nas duas emendas; com 'casar_bordas': k, o trecho copiado é corrigido para casar com as k colunas de
    fora em cada lado. Ex.: apagar um selo de uma barra de textura uniforme."""
    x0, x1 = r["colunas"]
    sx, s = r["de"], r.get("suave", 0)
    w = x1 - x0
    if not (0 <= x0 < x1 <= im.width and 0 <= sx and sx + w <= im.width and 0 <= s <= w // 2):
        sys.exit(f"texturas_derivadas: remendo {r} fora de {onde} ({im.width}x{im.height}); nada foi gravado.")
    a = np.asarray(im.convert("RGBA")).astype(np.float64)
    novo = a[:, sx:sx + w].copy()
    k = r.get("casar_bordas", 0)
    if k:
        # Diferença (por linha e canal) entre as k colunas logo fora do remendo e as k primeiras/últimas do trecho
        # copiado, distribuída linearmente pela largura: as emendas ficam sem degrau de brilho ou cor.
        if x0 - k < 0 or x1 + k > im.width:
            sys.exit(f"texturas_derivadas: remendo {r} sem {k} coluna(s) de cada lado em {onde}; nada foi gravado.")
        dl = a[:, x0 - k:x0].mean(axis=1) - novo[:, :k].mean(axis=1)
        dr = a[:, x1:x1 + k].mean(axis=1) - novo[:, -k:].mean(axis=1)
        t = np.linspace(0, 1, w)[None, :, None]
        novo += dl[:, None, :] * (1 - t) + dr[:, None, :] * t
    peso = np.ones(w)
    if s:
        rampa = (np.arange(s) + 1) / (s + 1)
        peso[:s], peso[-s:] = rampa, rampa[::-1]
    a[:, x0:x1] = novo * peso[None, :, None] + a[:, x0:x1] * (1 - peso[None, :, None])
    return Image.fromarray(np.clip(np.rint(a), 0, 255).astype(np.uint8), "RGBA")


def ajustar_controle(texto, nome_controle, atributos):
    """Muda só os atributos de posição/tamanho na tag de abertura do controle. Devolve (texto, n), onde n é o
    número de controles com esse Name (só ajusta quando n == 1)."""
    achados = list(_abertura_controle(nome_controle).finditer(texto))
    if len(achados) != 1:
        return texto, len(achados)
    m = achados[0]
    tag = m.group(0)
    for nome, valor in atributos.items():
        tag = _definir_attr(tag, nome, str(valor))
    return texto[:m.start()] + tag + texto[m.end():], 1


def _conferir_ajustes(nome_arquivo, ajustes):
    """Atributo permitido e valor inteiro; senão aborta sem gravar."""
    if not isinstance(ajustes, dict) or not ajustes:
        sys.exit(f"{nome_arquivo}: ajustar_controles precisa de {{controle: {{atributo: valor}}}}; nada foi gravado.")
    for ctl, attrs in ajustes.items():
        if not isinstance(attrs, dict) or not attrs:
            sys.exit(f"{nome_arquivo}: o ajuste do controle {ctl} está vazio; nada foi gravado.")
        for a, v in attrs.items():
            if a not in ATRIBUTOS_AJUSTAVEIS:
                sys.exit(f"{nome_arquivo}: o controle {ctl} pede o atributo {a}, fora de "
                         f"{', '.join(ATRIBUTOS_AJUSTAVEIS)}; nada foi gravado.")
            if isinstance(v, bool) or not isinstance(v, int):
                sys.exit(f"{nome_arquivo}: o controle {ctl} pede {a}={v!r}, que não é número inteiro; "
                         "nada foi gravado.")


def _bloco_controle(texto, nome_arquivo, ctl):
    """(início, fim) do controle inteiro (<TIPO Name="ctl"> ... </TIPO>); aborta se não houver exatamente um."""
    pad = re.compile(r'<(\w+)\s+Name="' + re.escape(ctl) + r'"(?:[^>]*?/>|[^>]*>.*?</\1\s*>)', re.S)
    achados = list(pad.finditer(texto))
    if len(achados) != 1:
        sys.exit(f"{nome_arquivo}: o controle {ctl} {'não existe' if not achados else f'aparece {len(achados)} vezes'} "
                 "no XML da base; nada foi gravado.")
    return achados[0].start(), achados[0].end()


def ajustar_texto_controle(texto, nome_arquivo, ctl, atributos):
    """Muda atributos do <Text .../> de um controle (cor, contorno). Devolve o texto."""
    i, f = _bloco_controle(texto, nome_arquivo, ctl)
    bloco = texto[i:f]
    m = re.search(r'<Text\b[^>]*?/>', bloco)
    if not m:
        sys.exit(f"{nome_arquivo}: o controle {ctl} não tem <Text>; nada foi gravado.")
    tag = m.group(0)
    for nome, valor in atributos.items():
        tag = _definir_attr(tag, nome, str(valor))
    return texto[:i] + bloco[:m.start()] + tag + bloco[m.end():] + texto[f:]


def trocar_imagens_controle(texto, nome_arquivo, ctl, imagens):
    """Troca o FileName de imagens do controle ({"NormalImage": "0ZiG\\..."}). Devolve o texto."""
    i, f = _bloco_controle(texto, nome_arquivo, ctl)
    bloco = texto[i:f]
    for tag, arquivo in imagens.items():
        pad = re.compile(r'(<' + re.escape(tag) + r'\s+FileName=")[^"]*(")')
        if len(pad.findall(bloco)) != 1:
            sys.exit(f"{nome_arquivo}: o controle {ctl} não tem exatamente um {tag}; nada foi gravado.")
        bloco = pad.sub(lambda m: m.group(1) + arquivo + m.group(2), bloco)
    return texto[:i] + bloco + texto[f:]


_RE_ABERTURA_QUALQUER = re.compile(r'<(\w+)\s+Name="([^"]*)"([^>]*?)/?>', re.S)


def _retangulos_controles(texto):
    """[(nome, x, y, largura, altura)] dos controles com área, sem a janela (DIALOG) e sem os escondidos em -9999."""
    out = []
    for m in _RE_ABERTURA_QUALQUER.finditer(texto):
        if m.group(1).upper() == "DIALOG":
            continue

        def attr(a):
            r = re.search(r'(?<![A-Za-z])' + a + r'="(-?\d+)"', m.group(3))
            return int(r.group(1)) if r else 0
        x, y, w, h = attr("x"), attr("y"), attr("Width"), attr("Height")
        if x <= -900 or y <= -900 or w <= 0 or h <= 0:
            continue
        out.append((m.group(2), x, y, w, h))
    return out


def inserir_controles(texto, nome_arquivo, controles, fundo=()):
    """Inclui controles novos (cada um: lista das linhas do XML completo do controle, recuo relativo ao da janela)
    logo antes do </DIALOG>, com o recuo e a quebra de linha do arquivo. Aborta sem gravar se o Name já existe, se
    o trecho não é um controle só, se cobre outro controle visível (fora os de 'fundo') ou se não fica exatamente
    uma vez no resultado. Devolve (texto, n)."""
    if not isinstance(controles, list) or not controles:
        sys.exit(f"{nome_arquivo}: inserir_controles precisa de uma lista de controles; nada foi gravado.")
    quebra = "\r\n" if "\r\n" in texto else "\n"
    for linhas in controles:
        if not isinstance(linhas, list) or not linhas or not all(isinstance(s, str) for s in linhas):
            sys.exit(f"{nome_arquivo}: cada controle de inserir_controles é uma lista de linhas; nada foi gravado.")
        trecho = quebra.join("\t" + s for s in linhas)
        m = _RE_ABERTURA_QUALQUER.match(trecho.lstrip("\t"))
        if not m:
            sys.exit(f"{nome_arquivo}: o controle a incluir não começa com <TIPO Name=\"...\">; nada foi gravado.")
        ctl = m.group(2)
        bloco = re.compile(r'<(\w+)\s+Name="' + re.escape(ctl) + r'"(?:[^>]*?/>|[^>]*>.*?</\1\s*>)', re.S)
        inteiro = bloco.fullmatch(trecho.lstrip("\t"))
        if not inteiro or len(_RE_ABERTURA_QUALQUER.findall(trecho)) != 1:
            sys.exit(f"{nome_arquivo}: o trecho do controle {ctl} não é um controle completo e só um; "
                     "nada foi gravado.")
        if _abertura_controle(ctl).search(texto):
            sys.exit(f"{nome_arquivo}: o controle {ctl} a incluir já existe no XML da base; nada foi gravado.")
        novo = _retangulos_controles(trecho)
        if len(novo) != 1:
            sys.exit(f"{nome_arquivo}: o controle {ctl} a incluir precisa de x, y, Width e Height visíveis; "
                     "nada foi gravado.")
        _, x, y, w, h = novo[0]
        for outro, ox, oy, ow, oh in _retangulos_controles(texto):
            if outro in fundo:
                continue
            if x < ox + ow and ox < x + w and y < oy + oh and oy < y + h:
                sys.exit(f"{nome_arquivo}: o controle {ctl} a incluir cobre o controle {outro}; nada foi gravado.")
        fim = list(re.finditer(r'</DIALOG\s*>', texto, re.I))
        if len(fim) != 1:
            sys.exit(f"{nome_arquivo}: o XML não tem exatamente um </DIALOG>; nada foi gravado.")
        i = fim[0].start()
        texto = texto[:i] + trecho + quebra + texto[i:]
        if len(_abertura_controle(ctl).findall(texto)) != 1:
            sys.exit(f"{nome_arquivo}: o controle {ctl} não ficou exatamente uma vez no XML; nada foi gravado.")
    return texto, len(controles)


def aplicar_regra_layout(texto, regra, nome_arquivo):
    """Aplica uma regra do layout_texto (cor de texto, remoção, ajuste de posição/tamanho ou inclusão de controles,
    texto ou imagens de um controle). Devolve (texto, n)."""
    if "inserir_controles" in regra:
        return inserir_controles(texto, nome_arquivo, regra["inserir_controles"], regra.get("fundo", ()))
    if "texto_controles" in regra:
        for ctl, attrs in regra["texto_controles"].items():
            texto = ajustar_texto_controle(texto, nome_arquivo, ctl, attrs)
        return texto, sum(len(a) for a in regra["texto_controles"].values())
    if "imagens_controles" in regra:
        for ctl, imgs in regra["imagens_controles"].items():
            texto = trocar_imagens_controle(texto, nome_arquivo, ctl, imgs)
        return texto, sum(len(a) for a in regra["imagens_controles"].values())
    if "ajustar_controles" in regra:
        ajustes = regra["ajustar_controles"]
        _conferir_ajustes(nome_arquivo, ajustes)
        total = 0
        for ctl, attrs in ajustes.items():
            texto, n = ajustar_controle(texto, ctl, attrs)
            if n != 1:
                sys.exit(f"{nome_arquivo}: o controle {ctl} {'não existe' if not n else f'aparece {n} vezes'} "
                         "no XML da base; nada foi gravado.")
            tag = _abertura_controle(ctl).search(texto).group(0)
            for a, v in attrs.items():
                lido = re.search(r'(?<![A-Za-z])' + a + r'="([^"]*)"', tag)
                if not lido or lido.group(1) != str(v):
                    sys.exit(f"{nome_arquivo}: o controle {ctl} não ficou com {a}={v}; nada foi gravado.")
            total += len(attrs)
        return texto, total
    if "remover_controles" in regra:
        total = 0
        for ctl in regra["remover_controles"]:
            texto, n = remover_controle(texto, ctl)
            if n != 1:
                sys.exit(f"{nome_arquivo}: o controle {ctl} {'não existe' if not n else f'aparece {n} vezes'} "
                         "no XML da base; nada foi gravado.")
            total += n
        return texto, total
    return aplicar_regra_texto(texto, regra)


def montar_layouts(base_if):
    """{nome_minúsculo: bytes} dos XML alterados conforme tema.json -> layout_texto, e relatório."""
    import fnmatch
    novos, relatorio = {}, []
    regras = TEMA.get("layout_texto", [])
    for e in base_if.entries:
        nome = base_if.name(e)
        aplicaveis = [r for r in regras if fnmatch.fnmatch(nome, r["arquivos"].lower())]
        if not aplicaveis:
            continue
        dados = base_if.read(e)
        texto, enc, bom = decodificar_xml(dados)
        total = 0
        for r in aplicaveis:
            texto, n = aplicar_regra_layout(texto, r, nome)
            total += n
        if not total:
            continue
        novo = bom + texto.encode(enc)
        # releitura: mesma codificação e mesmo texto
        texto2, enc2, bom2 = decodificar_xml(novo)
        if (texto2, enc2, bom2) != (texto, enc, bom):
            sys.exit(f"{nome}: o XML ajustado não relê igual; nada foi gravado.")
        novos[nome] = novo
        relatorio.append((nome, total))
    return novos, relatorio


def conferir_xml(dados):
    decodificar_xml(dados)


# ================================================================ letras de direção do minimapa

class ErroDirecoes(ValueError):
    pass


def _fonte_direcoes(cfg, px):
    for nome in cfg.get("fontes", []):
        try:
            return ImageFont.truetype(nome, px)
        except OSError:
            continue
    raise ErroDirecoes(f"nenhuma das fontes {cfg.get('fontes')} foi encontrada")


def _cor_valida(c):
    return isinstance(c, list) and len(c) == 3 and all(isinstance(v, int) and not isinstance(v, bool)
                                                      and 0 <= v <= 255 for v in c)


def desenhar_direcoes(cfg, variante=None):
    """Textura RGBA das letras de direção (fundo transparente), sempre igual para a mesma configuração.
    Aborta (ErroDirecoes) se a configuração for inválida ou se alguma letra não couber na textura."""
    nome = variante or cfg.get("variante_ativa")
    var = cfg.get("variantes", {}).get(nome)
    if not var:
        raise ErroDirecoes(f"variante '{nome}' não existe em direcoes_minimapa.variantes")
    erros = []
    for campo in ("largura", "altura", "raio", "fonte_px"):
        v = var.get(campo)
        if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
            erros.append(f"{campo}={v!r} precisa ser inteiro positivo")
    cp = var.get("contorno_px", 1)
    if isinstance(cp, bool) or not isinstance(cp, int) or cp < 0:
        erros.append(f"contorno_px={cp!r} precisa ser inteiro >= 0")
    for campo in ("cor", "contorno"):
        if not _cor_valida(cfg.get(campo)):
            erros.append(f"{campo}={cfg.get(campo)!r} precisa ser [r, g, b] de 0 a 255")
    letras = cfg.get("letras", {})
    if sorted(letras) != ["L", "N", "O", "S"]:
        erros.append(f"letras precisa ter N, S, L e O (tem {sorted(letras)})")
    if erros:
        raise ErroDirecoes(f"variante {nome}: " + "; ".join(erros))
    w, h = var["largura"], var["altura"]
    fonte = _fonte_direcoes(cfg, var["fonte_px"])
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = w / 2, h / 2
    for letra, (dx, dy) in sorted(letras.items()):
        pos = (cx + dx * var["raio"], cy + dy * var["raio"])
        x0, y0, x1, y1 = d.textbbox(pos, letra, font=fonte, anchor="mm", stroke_width=cp)
        if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
            raise ErroDirecoes(f"variante {nome}: a letra {letra} não cabe na textura {w}x{h} "
                               f"(caixa {x0},{y0}-{x1},{y1}); reduza o raio ou a fonte")
        d.text(pos, letra, font=fonte, anchor="mm", fill=tuple(cfg["cor"]) + (255,),
               stroke_width=cp, stroke_fill=tuple(cfg["contorno"]) + (255,))
    return im


def montar_direcoes(base):
    """(caminho_minúsculo, bytes, imagem) da textura das direções, no formato do original; None sem configuração."""
    cfg = TEMA.get("direcoes_minimapa")
    if not cfg:
        return None
    caminho_arq = cfg["arquivo"].lower()
    orig = base.read_name(caminho_arq)
    _tipo, bpp, _topo = info_tga(orig)
    if bpp != 32:
        raise ErroDirecoes(f"{cfg['arquivo']}: o original tem {bpp} bits; esperado 32 (com alpha)")
    im = desenhar_direcoes(cfg)
    dados = gravar_tga(im, orig)
    relida = abrir_imagem(dados).convert("RGBA")
    if relida.size != im.size or relida.tobytes() != im.tobytes():
        raise ErroDirecoes(f"{cfg['arquivo']}: a textura gravada não relê igual")
    return caminho_arq, dados, im


# ================================================================ tamanhos do minimapa (instalador)

def _atributo(tag, nome):
    m = re.search(r'(?<![A-Za-z])' + nome + r'="(-?\d+)"', tag)
    return int(m.group(1)) if m else None


def _tag_controle(texto, controle, onde):
    achados = list(_abertura_controle(controle).finditer(texto))
    if len(achados) != 1:
        raise ErroDirecoes(f"{onde}: o controle {controle} "
                           f"{'não existe' if not achados else f'aparece {len(achados)} vezes'} no minimapa do tema")
    return achados[0].group(0)


def _centro(texto, controle, onde):
    tag = _tag_controle(texto, controle, onde)
    x, y, w, h = (_atributo(tag, a) for a in ("x", "y", "Width", "Height"))
    if None in (x, y, w, h):
        raise ErroDirecoes(f"{onde}: o controle {controle} não tem posição e tamanho")
    return x + w / 2, y + h / 2, w, h


def conferir_letras_no_circulo(im, letras, onde):
    """Cada letra inteira dentro do círculo inscrito na textura (o radar redondo)."""
    w, h = im.size
    alfa = np.asarray(im.convert("RGBA"))[:, :, 3]
    ys, xs = np.nonzero(alfa)
    dist = np.hypot(xs + 0.5 - w / 2, ys + 0.5 - h / 2)
    fora = dist > min(w, h) / 2
    for x, y in zip(xs[fora], ys[fora]):
        dx, dy = x + 0.5 - w / 2, y + 0.5 - h / 2
        letra = max(letras, key=lambda k: letras[k][0] * dx + letras[k][1] * dy)
        raise ErroDirecoes(f"{onde}: a letra {letra} sai do círculo do radar ({w}x{h}); reduza o raio ou a fonte")


def mapa_do_tamanho(dados, nome, cfg=None):
    """map.xml (bytes) do tamanho, derivado do map.xml do tema. Aborta (ErroDirecoes) sem gravar nada."""
    cfg = cfg or TEMA["minimapa_tamanhos"]
    tam = cfg["tamanhos"][nome]
    onde = f"minimapa {nome}"
    texto, enc, bom = decodificar_xml(dados)
    original = texto
    ajustes = {c: dict(a) for c, a in tam.get("ajustar_controles", {}).items()}
    for d in tam.get("deslocar_controles", []):
        for c in d["controles"]:
            if c in ajustes:
                raise ErroDirecoes(f"{onde}: o controle {c} está em mais de um ajuste")
            tag = _tag_controle(original, c, onde)
            x, y = _atributo(tag, "x") or 0, _atributo(tag, "y") or 0
            ajustes[c] = {k: v for k, v, muda in (("x", x + d["dx"], d["dx"]), ("y", y + d["dy"], d["dy"])) if muda}
    for c, attrs in ajustes.items():
        _tag_controle(texto, c, onde)
        for a, v in attrs.items():
            if a not in ATRIBUTOS_AJUSTAVEIS or isinstance(v, bool) or not isinstance(v, int):
                raise ErroDirecoes(f"{onde}: o controle {c} pede {a}={v!r}, que não é um ajuste válido")
        texto, _n = ajustar_controle(texto, c, attrs)
        tag = _tag_controle(texto, c, onde)
        for a, v in attrs.items():
            if _atributo(tag, a) != v:
                raise ErroDirecoes(f"{onde}: o controle {c} não ficou com {a}={v}")
    texto = _imagem_aviso_carta(texto, cfg, nome, onde)
    cx, cy, w, h = _centro(texto, cfg["radar"], onde)
    for c in cfg["centrados"]:
        x2, y2, _w, _h = _centro(texto, c, onde)
        if (x2, y2) != (cx, cy):
            raise ErroDirecoes(f"{onde}: o controle {c} tem o centro em {x2:g},{y2:g}, e o radar em {cx:g},{cy:g}")
    conferir_aviso_carta(texto, cfg, onde)
    var = TEMA["direcoes_minimapa"]["variantes"].get(tam["letras"])
    if not var or (var["largura"], var["altura"]) != (w, h):
        raise ErroDirecoes(f"{onde}: a textura das letras ({tam['letras']}) não tem o tamanho do radar ({w}x{h})")
    novo = bom + texto.encode(enc)
    if decodificar_xml(novo) != (texto, enc, bom):
        raise ErroDirecoes(f"{onde}: o XML ajustado não relê igual")
    return novo


def _imagem_aviso_carta(texto, cfg, nome, onde):
    """Põe no aviso de carta a imagem do tamanho (aviso_carta.imagens[nome]), se houver."""
    ac = cfg.get("aviso_carta") or {}
    arq = (ac.get("imagens") or {}).get(nome)
    if not arq:
        return texto
    pad = re.compile(r'(<(\w+)\s+Name="' + re.escape(ac["controle"]) + r'"[^>]*>.*?<CheckedImage\s+FileName=")'
                     r'[^"]*(".*?</\2\s*>)', re.S)
    if len(pad.findall(texto)) != 1:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({ac['controle']}) não tem exatamente uma CheckedImage")
    return pad.sub(lambda m: m.group(1) + arq + m.group(3), texto)


def retangulo_envelope(texto, cfg, onde):
    """(x, y, w, h) do envelope desenhado pelo jogo: o executável põe o controle em aviso_carta.origem_jogo (ignora o
    x/y do layout) e estica a imagem para Width x Height; a imagem do tema tem o envelope no canto inferior direito."""
    ac = cfg["aviso_carta"]
    tag = _tag_controle(texto, ac["controle"], onde)
    x, y, w, h = (_atributo(tag, a) for a in ("x", "y", "Width", "Height"))
    if None in (x, y, w, h) or not w or not h:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({ac['controle']}) precisa de x, y, Width e Height")
    if not ac.get("origem_jogo"):
        return x, y, w, h
    ox, oy = ac["origem_jogo"]
    if (x, y) != (ox, oy):
        raise ErroDirecoes(f"{onde}: o aviso de carta está em {x},{y}, mas o jogo sempre o desenha em {ox},{oy} "
                           "(ignora o x/y do layout); mude Width/Height e a imagem, não a posição")
    if x + w > 440 or y + h > 440:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({x},{y} {w}x{h}) sai do minimapa (440x440)")
    ew, eh = ac["envelope"]
    if w < ew or h < eh:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({w}x{h}) é menor que o envelope ({ew}x{eh})")
    return x + w - ew, y + h - eh, ew, eh


def _retangulos_visiveis(texto):
    """{controle: (x, y, w, h)} dos controles com posição dentro do minimapa (440x440)."""
    r = {}
    for m in re.finditer(r'<(\w+)\s+Name="([^"]+)"[^>]*?/?>', texto):
        tag = m.group(0)
        x, y, w, h = (_atributo(tag, a) for a in ("x", "y", "Width", "Height"))
        if x is None or y is None or not (0 <= x < 440 and 0 <= y < 440):
            continue
        r[m.group(2)] = (x, y, w or 0, h or 0)
    return r


def conferir_aviso_carta(texto, cfg, onde):
    """O aviso de carta tem que ficar dentro do minimapa, fora do círculo do radar, da área dos textos (que crescem
    conforme o nome do lugar) e dos outros controles visíveis. Aborta (ErroDirecoes) dizendo tamanho e controle."""
    ac = cfg.get("aviso_carta")
    if not ac:
        return
    x, y, w, h = retangulo_envelope(texto, cfg, onde)
    if x < 0 or y < 0 or x + w > 440 or y + h > 440:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({x},{y} {w}x{h}) sai do minimapa (440x440)")

    def cruza(a, b):
        return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]

    aviso = (x, y, w, h)
    rets = _retangulos_visiveis(texto)
    lmax, alt = ac["largura_max_textos"], ac["altura_linha"]
    areas = {}
    for c in ac.get("textos_direita", []):
        if c in rets:
            tx, ty = rets[c][:2]
            areas[c + " (área do texto)"] = (tx - lmax, ty, lmax, alt)
    for c in ac.get("textos_esquerda", []):
        if c in rets:
            tx, ty = rets[c][:2]
            areas[c + " (área do texto)"] = (tx, ty, lmax, alt)
    for c, rr in rets.items():
        if c != ac["controle"] and c not in ac.get("ignorar", []) and rr[2] and rr[3]:
            areas[c] = rr
    for c, rr in areas.items():
        if cruza(aviso, rr):
            raise ErroDirecoes(f"{onde}: o aviso de carta ({x},{y} {w}x{h}) encosta em {c} {rr}")
    cx, cy, rw, rh = _centro(texto, cfg["radar"], onde)
    px, py = min(max(cx, x), x + w), min(max(cy, y), y + h)
    if (px - cx) ** 2 + (py - cy) ** 2 < (min(rw, rh) / 2) ** 2:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({x},{y} {w}x{h}) fica sobre o círculo do radar")


def gerar_tamanhos_minimapa(interfaces, surfaces):
    """{tamanho: {"map.xml": bytes, "minimapdir.tga": bytes}} dos tamanhos que diferem do tema, para o instalador.

    interfaces/surfaces: Pck abertos da versão publicada (só leitura). Os pacotes do tema não mudam."""
    cfg, dcfg = TEMA["minimapa_tamanhos"], TEMA["direcoes_minimapa"]
    base = interfaces.read_name(cfg["arquivo"])
    r = tamanhos_do_minimapa(base, surfaces.read_name(dcfg["arquivo"]))
    conferir_imagem_aviso(base, surfaces, cfg, "minimapa grande")
    for nome, arqs in r.items():
        conferir_imagem_aviso(arqs["map.xml"], surfaces, cfg, f"minimapa {nome}")
    return r


def conferir_imagem_aviso(dados, surfaces, cfg, onde):
    """A imagem do aviso de carta existe no surfaces.pck e tem o tamanho do controle (o jogo a estica)."""
    ac = cfg.get("aviso_carta") or {}
    if not ac.get("origem_jogo"):
        return
    texto = decodificar_xml(dados)[0] if isinstance(dados, bytes) else dados
    m = re.search(r'<(\w+)\s+Name="' + re.escape(ac["controle"]) + r'"[^>]*>.*?<CheckedImage\s+FileName="([^"]+)"'
                  r'.*?</\1\s*>', texto, re.S)
    if not m:
        raise ErroDirecoes(f"{onde}: o aviso de carta ({ac['controle']}) não tem CheckedImage")
    chave = "surfaces\\" + m.group(2).lower()
    if surfaces.find(chave) is None:
        raise ErroDirecoes(f"{onde}: a imagem do aviso de carta ({m.group(2)}) não está no surfaces.pck")
    tag = _tag_controle(texto, ac["controle"], onde)
    tam = (_atributo(tag, "Width"), _atributo(tag, "Height"))
    im = abrir_imagem(surfaces.read_name(chave))
    if im.size != tam:
        raise ErroDirecoes(f"{onde}: a imagem do aviso de carta tem {im.width}x{im.height}, e o controle "
                           f"{tam[0]}x{tam[1]}; o jogo a esticaria e o envelope sairia do lugar")
    ew, eh = ac["envelope"]
    caixa = im.convert("RGBA").getchannel("A").getbbox()
    if caixa is None or caixa[0] < tam[0] - ew or caixa[1] < tam[1] - eh:
        raise ErroDirecoes(f"{onde}: a imagem do aviso de carta tem desenho fora do canto inferior direito "
                           f"({ew}x{eh}): {caixa}")


def tamanhos_do_minimapa(base_map, base_tga):
    """Como gerar_tamanhos_minimapa, a partir do map.xml e das letras do grande (bytes)."""
    cfg, dcfg = TEMA["minimapa_tamanhos"], TEMA["direcoes_minimapa"]
    r = {}
    conferir_aviso_carta(decodificar_xml(base_map)[0], cfg, "minimapa grande")
    for nome, tam in cfg["tamanhos"].items():
        mapa = mapa_do_tamanho(base_map, nome, cfg)
        im = desenhar_direcoes(dcfg, tam["letras"])
        conferir_letras_no_circulo(im, dcfg["letras"], f"minimapa {nome}")
        tga = gravar_tga(im, base_tga)
        relida = abrir_imagem(tga).convert("RGBA")
        if relida.size != im.size or relida.tobytes() != im.tobytes():
            raise ErroDirecoes(f"minimapa {nome}: a textura gravada não relê igual")
        r[nome] = {"map.xml": mapa, "minimapdir.tga": tga}
    return r


def _compor_minimapa(mapa, tga, surfaces, fundo, modo, cor=(58, 74, 62, 255)):
    """Simula o canto da tela: fundo, radar, letras, moldura e botões, nas posições do map.xml."""
    texto, _e, _b = decodificar_xml(mapa)
    tela = Image.new("RGBA", (440, 440), cor)
    cx, cy, w, h = _centro(texto, TEMA["minimapa_tamanhos"]["radar"], "prévia")
    radar = ImageOps.fit(fundo, (w, h)).convert("RGBA")
    if modo == "cover1":
        m = Image.new("L", (w * 4, h * 4), 0)
        ImageDraw.Draw(m).ellipse((0, 0, w * 4 - 1, h * 4 - 1), fill=255)
        radar.putalpha(m.resize((w, h), Image.LANCZOS))
    tela.alpha_composite(radar, (int(cx - w / 2), int(cy - h / 2)))
    letras = abrir_imagem(tga).convert("RGBA")
    tela.alpha_composite(letras, (int(cx - letras.width / 2), int(cy - letras.height / 2)))
    for m in re.finditer(r"<(\w+) Name=\"([^\"]+)\"[^>]*?(/?)>(.*?)(?=</\1>|<\w+ Name=|$)", texto, re.S):
        tag, nome, corpo = m.group(0)[:m.group(0).index(">") + 1], m.group(2), m.group(4)
        if nome in ("cover", "cover1") and nome != modo or nome in ("Hide_2", "Win_Map"):
            continue
        arq = re.search(r'FileName="([^"]+)"', corpo if not m.group(3) else "")
        x, y, w2, h2 = (_atributo(tag, a) for a in ("x", "y", "Width", "Height"))
        if not arq or None in (x, y, w2, h2) or not (0 <= x < 440 and 0 <= y < 440) or not w2 or not h2:
            continue
        chave = "surfaces\\" + arq.group(1).lower()
        if surfaces.find(chave) is None:
            continue
        im = abrir_imagem(surfaces.read_name(chave)).convert("RGBA").resize((w2, h2), Image.LANCZOS)
        if not nome.startswith("cover") and "Frames" in corpo.split(">")[0]:
            continue
        tela.alpha_composite(im, (x, y))
    return tela


def cmd_minimapas(args):
    """Gera os tamanhos do minimapa e a prévia em saida\\, sem mudar os pacotes do tema."""
    pasta = pasta_versao(args.versao or TEMA["versao_atual"])
    with Pck(os.path.join(pasta, "interfaces.pck")) as i, Pck(os.path.join(pasta, "surfaces.pck")) as s:
        tams = gerar_tamanhos_minimapa(i, s)
        grande = {"map.xml": i.read_name(TEMA["minimapa_tamanhos"]["arquivo"]),
                  "minimapdir.tga": s.read_name(TEMA["direcoes_minimapa"]["arquivo"])}
        ordem = [("original", tams["original"]), ("compacto", tams["compacto"]), ("grande (de hoje)", grande)]
        fundo = Image.effect_noise((232, 232), 60).convert("L")
        fundo = ImageOps.colorize(fundo.filter(ImageFilter.GaussianBlur(3)), (46, 60, 40), (150, 140, 100))
        folha = Image.new("RGB", (460 * len(ordem) + 20, 2 * 350 + 60), (24, 24, 26))
        d = ImageDraw.Draw(folha)
        for col, (nome, arqs) in enumerate(ordem):
            for lin, modo in enumerate(("cover1", "cover")):
                im = _compor_minimapa(arqs["map.xml"], arqs["minimapdir.tga"], s, fundo, modo)
                folha.paste(im.crop((0, 0, 440, 330)).convert("RGB"), (20 + 460 * col, 40 + 350 * lin))
            d.text((24 + 460 * col, 10), nome, fill="white", font=_fonte_ttf("arialbd.ttf", 18))
    os.makedirs(SAIDA, exist_ok=True)
    destino = os.path.join(SAIDA, "previa_minimapas.png")
    folha.save(destino)
    print(f"Tamanhos gerados: {', '.join(tams)}\nPrévia: {destino}")


# ================================================================ gravação

def gravar_tga(im, original_data):
    """TGA sem RLE com a mesma profundidade (24/32 bits) e origem do original."""
    _tipo, bpp, topo = info_tga(original_data)
    w, h = im.size
    if bpp == 32:
        raw_mode, desc = "BGRA", 8
        im = im.convert("RGBA")
    else:
        raw_mode, desc, bpp = "BGR", 0, 24
        im = im.convert("RGB")
    if not topo:
        im = im.transpose(Image.FLIP_TOP_BOTTOM)
    desc |= 0x20 if topo else 0
    head = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, w, h, bpp, desc)
    return head + im.tobytes("raw", raw_mode)


def gravar(im, alvo, original_data):
    fmt = alvo["formato"]
    buf = io.BytesIO()
    if fmt == "jpg":
        im.convert("RGB").save(buf, "JPEG", quality=TEMA["jpg_qualidade"], optimize=True)
        return buf.getvalue()
    if fmt == "tga":
        return gravar_tga(im, original_data)
    if fmt == "png":
        im.save(buf, "PNG", optimize=True)
        return buf.getvalue()
    if fmt == "dds":
        w, h = im.size
        head = bytearray(128)
        head[:4] = b"DDS "
        struct.pack_into("<IIIIIII", head, 4, 124, 0x100F, h, w, w * 4, 0, 1)
        struct.pack_into("<IIIIIIII", head, 76, 32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
        struct.pack_into("<I", head, 108, 0x1000)
        return bytes(head) + im.convert("RGBA").tobytes("raw", "BGRA")
    raise ValueError(f"formato não suportado: {fmt}")


def montar_alvos(slot, arte, base):
    """{caminho_minúsculo: bytes} e {caminho: imagem RGBA} de todos os alvos do slot."""
    dados, imagens = {}, {}
    for alvo in slot["alvos"]:
        orig_data = base.read_name(alvo["caminho"])
        original = abrir_imagem(orig_data)
        im = ajustar(arte, slot, alvo, original, base)
        if slot.get("cupom"):
            im = aplicar_cupom(im)
        dados[alvo["caminho"].lower()] = gravar(im, alvo, orig_data)
        imagens[alvo["caminho"]] = im
    return dados, imagens


# ================================================================ provedores de imagem

class ErroProvedor(Exception):
    pass


def chave(nome):
    return os.environ.get(ENV_KEYS[nome], "").strip()


def escolher_provedor():
    for nome in TEMA["provedor"]["prioridade"]:
        if chave(nome):
            return nome
    sys.exit("Nenhuma chave de API definida. No PowerShell (fora do Claude Code), rode:\n"
             '    setx OPENAI_API_KEY "sk-..."     (ou setx GEMINI_API_KEY "...")\n'
             "e abra o terminal de novo.")


def limpar_segredo(msg):
    for nome in ENV_KEYS:
        k = chave(nome)
        if k:
            msg = msg.replace(k, "***")
    return re.sub(r"(sk-[A-Za-z0-9_\-]{4})[A-Za-z0-9_\-]+", r"\1***", msg)


def gerar_openai(prompt, tamanho, referencia):
    try:
        from openai import OpenAI
    except ImportError:
        raise ErroProvedor("pacote 'openai' não instalado (python -m pip install openai)")
    cfg = TEMA["provedor"]["openai"]
    cliente = OpenAI(api_key=chave("openai"), timeout=600, max_retries=2)
    with open(referencia, "rb") as ref:
        r = cliente.images.edit(model=cfg["modelo"], image=[ref], prompt=prompt, size=tamanho,
                                quality=cfg.get("qualidade", "high"), n=1)
    return base64.b64decode(r.data[0].b64_json), cfg["modelo"]


def gerar_gemini(prompt, tamanho, referencia):
    import urllib.request
    cfg = TEMA["provedor"]["gemini"]
    w, h = (int(x) for x in tamanho.split("x"))
    proporcao = {(1536, 1024): "3:2", (1024, 1536): "2:3", (1024, 1024): "1:1"}.get((w, h), "1:1")
    with open(referencia, "rb") as f:
        ref_b64 = base64.b64encode(f.read()).decode()
    corpo = {
        "contents": [{"parts": [{"text": prompt},
                                {"inline_data": {"mime_type": "image/jpeg", "data": ref_b64}}]}],
        "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": proporcao}},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['modelo']}:generateContent"
    req = urllib.request.Request(url, data=json.dumps(corpo).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": chave("gemini")})
    with urllib.request.urlopen(req, timeout=600) as resp:
        dados = json.load(resp)
    for cand in dados.get("candidates", []):
        for parte in cand.get("content", {}).get("parts", []):
            inline = parte.get("inline_data") or parte.get("inlineData")
            if inline:
                return base64.b64decode(inline["data"]), cfg["modelo"]
    raise ErroProvedor("resposta do Gemini sem imagem")


PROVEDORES = {"openai": gerar_openai, "gemini": gerar_gemini}


def montar_prompt(slot):
    base = TEMA["prompt_base_icone"] if slot.get("estilo") == "icone" else TEMA["prompt_base"]
    partes = [slot["prompt"]] if slot.get("fiel") else [base, slot["prompt"]]
    if slot["grupo"] == "carregamento":
        partes.append(TEMA["composicao_carregamento"])
    if slot.get("fundo") == "chroma":
        partes.append(TEMA["fundo_chroma"])
    if slot.get("titulo"):  # exceção pedida: só a palavra do título, grafia conferida na revisão
        partes.append(TEMA["restricoes_com_titulo"].format(titulo=slot["titulo"]))
    else:  # um slot pode ter restrições próprias (ex.: marcador_rainha, que precisa do dourado)
        partes.append(slot.get("restricoes") or TEMA["restricoes"])
    return "\n\n".join(partes)


def mesclar_regioes(caminho_origem, gerada, regioes, suavizar=24):
    """Mantém a arte de origem e usa a imagem gerada só dentro das regiões (elipses), com borda suave."""
    with open(caminho_origem, "rb") as f:
        origem = abrir_imagem(f.read()).convert("RGB")
    nova = gerada.convert("RGB").resize(origem.size, Image.LANCZOS)
    mascara = Image.new("L", origem.size, 0)
    d = ImageDraw.Draw(mascara)
    for caixa in regioes:
        d.ellipse(caixa, fill=255)
    return Image.composite(nova, origem, mascara.filter(ImageFilter.GaussianBlur(suavizar)))


def gerar_slot(slot, provedor, variante=None):
    """Gera uma versão do slot. variante = {"id", "prompt"} de slot["variantes"] (opções para escolha).
    Variante com "fiel" edita a imagem_ref; com "regioes", só essas áreas mudam."""
    prompt = montar_prompt({**slot, "prompt": variante["prompt"], "fiel": variante.get("fiel")} if variante else slot)
    v = (versoes(slot["id"]) or [0])[-1] + 1
    ref = os.path.join(AQUI, variante["imagem_ref"]) if variante and variante.get("imagem_ref") else caminho("referencia")
    png, modelo = PROVEDORES[provedor](prompt, slot["tamanho_geracao"], ref)
    im = abrir_imagem(png)
    if variante and variante.get("regioes"):
        im = mesclar_regioes(ref, im, variante["regioes"])
    destino = os.path.join(GERADA, f"{slot['id']}_v{v}.png")
    im.save(destino)
    meta = {"slot": slot["id"], "versao": v, "variante": variante["id"] if variante else None,
            "provedor": provedor, "modelo": modelo,
            "tamanho": f"{im.width}x{im.height}", "prompt": prompt,
            "data": datetime.datetime.now().isoformat(timespec="seconds")}
    with open(destino[:-4] + ".json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return destino


def cmd_gerar_variantes(args):
    """Uma geração por variante de cada slot pedido (pranchas de opções)."""
    tarefas = []
    for x in args.slots:
        if x not in SLOT:
            sys.exit(f"Slot desconhecido: {x}")
        vs = SLOT[x].get("variantes") or []
        if not vs:
            sys.exit(f"O slot {x} não tem 'variantes' no slots.json")
        tarefas += [(SLOT[x], v) for v in vs if not args.so or v["id"] in args.so]
    if not tarefas:
        print("Nada a gerar.")
        return
    provedor = escolher_provedor()
    print(f"{len(tarefas)} gerações ({provedor}, modelo {TEMA['provedor'][provedor]['modelo']}): "
          + ", ".join(f"{s['id']}/{v['id']}" for s, v in tarefas))
    if len(tarefas) > TEMA["confirmar_acima_de"] and not args.sim:
        if input("Confirmar? [s/N] ").strip().lower() not in ("s", "sim", "y"):
            sys.exit("Cancelado.")
    ok, falhas = 0, []
    for s, v in tarefas:
        try:
            print(f"  gerando {s['id']} / {v['id']}...", flush=True)
            print(f"    -> {os.path.relpath(gerar_slot(s, provedor, v), AQUI)}")
            ok += 1
        except Exception as ex:
            print(f"    FALHOU: {limpar_segredo(f'{type(ex).__name__}: {ex}')}")
            falhas.append(f"{s['id']}/{v['id']}")
    print(f"Geradas: {ok}. Falhas: {len(falhas)}" + (f" ({', '.join(falhas)})" if falhas else ""))


def cmd_gerar(args):
    if args.variantes:
        return cmd_gerar_variantes(args)
    if args.todos:
        alvo = [s for s in SLOTS if not aprovada(s["id"]) and "arte_de" not in s]
        if args.novos:
            alvo = [s for s in alvo if not versoes(s["id"])]
        if args.grupo:
            alvo = [s for s in alvo if s["grupo"] == args.grupo]
    else:
        faltam = [x for x in args.slots if x not in SLOT]
        if faltam:
            sys.exit(f"Slot(s) desconhecido(s): {', '.join(faltam)}")
        alvo = [SLOT[x] for x in args.slots]
    if not alvo:
        print("Nada a gerar.")
        return
    provedor = escolher_provedor()
    print(f"{len(alvo)} gerações ({provedor}, modelo {TEMA['provedor'][provedor]['modelo']}): "
          + ", ".join(s["id"] for s in alvo))
    if len(alvo) > TEMA["confirmar_acima_de"] and not args.sim:
        if input("Confirmar? [s/N] ").strip().lower() not in ("s", "sim", "y"):
            sys.exit("Cancelado.")
    ok, falhas = 0, []
    for s in alvo:
        try:
            print(f"  gerando {s['id']}...", flush=True)
            print(f"    -> {os.path.relpath(gerar_slot(s, provedor), AQUI)}")
            ok += 1
        except Exception as ex:  # segue com os demais
            msg = limpar_segredo(f"{type(ex).__name__}: {ex}")
            print(f"    FALHOU: {msg}")
            falhas.append(s["id"])
    print(f"Geradas: {ok}. Falhas: {len(falhas)}" + (f" ({', '.join(falhas)})" if falhas else ""))


# ================================================================ prancha / aprovar

def rotulo(d, xy, texto, cor="white"):
    d.text(xy, texto, fill=cor, stroke_width=2, stroke_fill="black")


def render_real(slot, arte, base):
    """Imagem do slot no tamanho em que aparece no jogo (primeiro alvo; marcador_boss sobre o mapa M)."""
    if slot["id"] == "marcador_boss":
        px = TEMA["mapas"]["bosses"]["marcador_px"]
        suj = recortar_sujeito(preparar_fonte(arte, slot))
        mk = reduzir_premultiplicado(conter_em(suj, px * 4, px * 4), (px, px))
        fundo = abrir_imagem(base.read_name(r"surfaces\ingame\world.dds")).convert("RGBA").crop((380, 290, 460, 350))
        fundo.alpha_composite(mk, (40 - px // 2, 30 - px // 2))
        return fundo
    alvo = slot["alvos"][0]
    original = abrir_imagem(base.read_name(alvo["caminho"]))
    im = ajustar(arte, slot, alvo, original, base)
    if alvo.get("ajuste") == "quadros":
        im = im.crop((0, 0, alvo["largura"], alvo["largura"]))
    return im


def prancha_opcoes(slot_id):
    s = SLOT[slot_id]
    vs = versoes(slot_id)
    if not vs:
        sys.exit(f"Nenhuma versão gerada de {slot_id}.")
    ap_meta = os.path.join(APROVADA, slot_id + ".json")
    v_ap = json.load(open(ap_meta, encoding="utf-8"))["versao"] if os.path.isfile(ap_meta) else None
    with Pck(caminho("base_pck")) as base:
        cels = []
        for v in vs:
            arte = Image.open(os.path.join(GERADA, f"{slot_id}_v{v}.png"))
            arte.load()
            meta_p = os.path.join(GERADA, f"{slot_id}_v{v}.json")
            var = json.load(open(meta_p, encoding="utf-8")).get("variante") if os.path.isfile(meta_p) else None
            real = render_real(s, arte, base).convert("RGBA")
            z = max(1, min(6, 240 // max(real.width, real.height)))
            cels.append((v, var, real, real.resize((real.width * z, real.height * z), Image.NEAREST), arte))
    cw = max(c[3].width for c in cels) + max(c[2].width for c in cels) + 220
    ch = max(max(c[3].height for c in cels), 200) + 30
    folha = Image.new("RGBA", (cw, ch * len(cels)), (35, 35, 35, 255))
    d = ImageDraw.Draw(folha)
    for i, (v, var, real, amp, arte) in enumerate(cels):
        y = i * ch
        cor = "red" if v == v_ap else "white"
        rotulo(d, (6, y + 4), f"{slot_id} v{v}" + (f"  [{var}]" if var else "") + ("  [APROVADA]" if v == v_ap else ""), cor)
        mini = preparar_fonte(arte, s).convert("RGBA")
        mini.thumbnail((200, 200))
        folha.alpha_composite(mini, (6, y + 26))
        folha.alpha_composite(real, (214, y + 26))
        folha.alpha_composite(amp, (224 + real.width, y + 26))
    destino = os.path.join(AQUI, f"prancha_{slot_id}.png")
    folha.convert("RGB").save(destino)
    print(f"Prancha de opções: {destino} (arte | tamanho real | ampliado)")


def cmd_prancha(args):
    if args.opcoes:
        return prancha_opcoes(args.opcoes)
    linhas = [(s, versoes(s["id"])) for s in SLOTS]
    linhas = [(s, vs) for s, vs in linhas if vs]
    if not linhas:
        sys.exit("Nenhuma arte gerada ainda.")
    tw, th, pad = 300, 200, 8
    cols = max(len(vs) for _, vs in linhas) + 1
    W = 180 + cols * (tw + pad)
    H = len(linhas) * (th + pad + 18) + pad
    folha = Image.new("RGB", (W, H), (22, 22, 22))
    d = ImageDraw.Draw(folha)
    xadrez = Image.new("RGB", (tw, th), (90, 90, 90))
    for i in range(0, tw, 16):
        for j in range(0, th, 16):
            if (i // 16 + j // 16) % 2:
                ImageDraw.Draw(xadrez).rectangle((i, j, i + 15, j + 15), fill=(140, 140, 140))
    for r, (s, vs) in enumerate(linhas):
        y = pad + r * (th + pad + 18)
        ap_meta = os.path.join(APROVADA, s["id"] + ".json")
        v_ap = json.load(open(ap_meta, encoding="utf-8"))["versao"] if os.path.isfile(ap_meta) else None
        rotulo(d, (8, y + th // 2), s["id"], "white")
        for c, v in enumerate(vs):
            x = 180 + c * (tw + pad)
            im = Image.open(os.path.join(GERADA, f"{s['id']}_v{v}.png"))
            im = preparar_fonte(im, s)
            im.thumbnail((tw, th))
            cel = xadrez.copy().convert("RGBA")
            cel.alpha_composite(im, ((tw - im.width) // 2, (th - im.height) // 2))
            folha.paste(cel.convert("RGB"), (x, y + 18))
            ok = v == v_ap
            rotulo(d, (x, y + 2), f"{s['id']}_v{v}" + ("  [APROVADA]" if ok else ""), "red" if ok else "white")
            if ok:
                d.rectangle((x - 3, y + 15, x + tw + 2, y + th + 20), outline=(230, 0, 0), width=3)
    os.makedirs(PRANCHAS, exist_ok=True)
    destino = os.path.join(PRANCHAS, "prancha.jpg")
    folha.save(destino, quality=88)
    print(f"Prancha: {destino}")


def cmd_aprovar(args):
    if args.slot not in SLOT:
        sys.exit(f"Slot desconhecido: {args.slot}")
    src = os.path.join(GERADA, f"{args.slot}_v{args.versao}.png")
    if not os.path.isfile(src):
        sys.exit(f"Versão não encontrada: {src}")
    shutil.copy2(src, os.path.join(APROVADA, args.slot + ".png"))
    meta_src = src[:-4] + ".json"
    meta = json.load(open(meta_src, encoding="utf-8")) if os.path.isfile(meta_src) else {}
    meta.update({"versao": args.versao, "aprovada_em": datetime.datetime.now().isoformat(timespec="seconds")})
    with open(os.path.join(APROVADA, args.slot + ".json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"Aprovado: {args.slot} v{args.versao}")


# ================================================================ cores do clã (v1.2.1)

PASTA_ORIGENS_CORES = os.path.join(SAIDA, "cores_cla_origens")


def cmd_cores_prancha(args):
    """Antes e depois das peças de cores_cla, a partir das origens guardadas pela última montagem e dos
    parâmetros atuais do tema.json (ajustar parâmetros não pede montagem nova). Telas de entrada à parte."""
    cfg = TEMA.get("cores_cla")
    if not cfg:
        sys.exit("tema.json não tem cores_cla.")
    try:
        origens = CC.Origens(PASTA_ORIGENS_CORES)
    except CC.CoresErro as ex:
        sys.exit(str(ex))
    faltam = [p["caminho"] for p in cfg["pecas"] if origens.find(p["caminho"]) is None]
    if faltam:
        print(f"  aviso: {len(faltam)} peça(s) sem origem na última montagem (rode o empacotar): {', '.join(faltam[:5])}")
    os.makedirs(SAIDA, exist_ok=True)
    grupos_jogo = [g for g in cfg["alvo"] if g != "entrada"]
    for nome, grupos, titulo in (("prancha_cores_cla.png", grupos_jogo, "Cores do clã — dentro do jogo (antes | depois)"),
                                 ("prancha_cores_cla_login.png", ["entrada"], "Cores do clã — login e seleção (antes | depois)")):
        destino = os.path.join(SAIDA, nome)
        n = CC.prancha(origens, cfg, destino, grupos, titulo)
        print(f"Prancha: {destino} ({n} peça(s); * = ainda não aprovada)")


def cmd_cores_aprovar(args):
    """Grava em tema.json -> cores_cla.aprovadas a impressão digital (origem da última montagem + parâmetros)."""
    p = os.path.join(AQUI, "tema.json")
    with open(p, encoding="utf-8") as f:
        bruto = json.load(f)
    cfg = bruto.get("cores_cla")
    if not cfg:
        sys.exit("tema.json não tem cores_cla.")
    try:
        origens = CC.Origens(PASTA_ORIGENS_CORES)
    except CC.CoresErro as ex:
        sys.exit(str(ex))
    caminhos = None
    if args.grupo:
        caminhos = [x["caminho"] for x in cfg["pecas"] if x.get("grupo", "detalhes") in args.grupo]
        if cfg.get("textos_alvo", "detalhes") in args.grupo:
            caminhos.append(CC.CHAVE_TEXTOS)
    elif args.caminho:
        caminhos = args.caminho
    elif not args.todas:
        sys.exit("Diga o que aprovar: --todas, --grupo <grupo> ou --caminho <caminho>.")
    faltam = [x["caminho"] for x in cfg["pecas"] if origens.find(x["caminho"]) is None
              and (caminhos is None or x["caminho"] in caminhos)]
    if faltam:
        sys.exit(f"{len(faltam)} peça(s) sem origem na última montagem; rode o empacotar antes: {', '.join(faltam[:5])}")
    try:
        n = CC.aprovar(origens, cfg, caminhos)
    except CC.CoresErro as ex:
        sys.exit(str(ex))
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(bruto, ensure_ascii=False, indent=2) + "\n")
    TEMA["cores_cla"]["aprovadas"] = cfg["aprovadas"]
    print(f"Aprovadas: {n} entrada(s) de cores_cla. Rode o empacotar para elas entrarem no pacote.")


# ================================================================ empacotar

def montar_pacote(destino, novos, base_path=None, conferir=abrir_imagem):
    """Copia o pacote da versão base para destino e aplica 'novos'. Verifica o resultado.
    A versão base nunca é escrita."""
    base_path = base_path or caminho("base_pck")
    antes = carimbo(base_path)
    hash_antes = sha256(base_path)
    tmp = destino + ".tmp"
    shutil.copyfile(base_path, tmp)
    with Pck(tmp, "r+b") as p:
        contagem = p.count
        p.replace_files(novos)
    with Pck(tmp) as p:
        if p.count != contagem:
            raise PckError(f"contagem de entradas mudou ({contagem} -> {p.count})")
        for nome, dados in novos.items():
            lido = p.read_name(nome)
            if lido != dados:
                raise PckError(f"conteúdo divergente em {nome}")
            if conferir:
                conferir(lido)
    if carimbo(base_path) != antes or sha256(base_path) != hash_antes:
        raise PckError(f"a versão base foi alterada! ({base_path})")
    os.replace(tmp, destino)
    print(f"  conferido: {len(novos)} arquivos, {contagem} entradas, base intacta (sha256 {hash_antes[:12]}…)")


def arte_do_slot(s):
    """Caminho da arte aprovada usada pelo slot ('arte_de' permite repetir a arte de outro slot)."""
    return aprovada(s.get("arte_de", s["id"]))


# ================================================================ origem do servidor

def validar_origem(pasta):
    """Confere a instalação original do servidor (somente leitura). Devolve {arquivo: carimbo}."""
    pasta = os.path.abspath(pasta)
    if not os.path.isdir(pasta):
        sys.exit(f"Origem do servidor não encontrada: {pasta}. Nada foi feito.")
    surf = os.path.join(pasta, "surfaces.pck")
    if not os.path.isfile(surf):
        sys.exit(f"A origem não tem surfaces.pck: {pasta}. Nada foi feito.")
    try:
        with Pck(surf) as p:
            if p.count < 1000:
                raise PckError(f"só {p.count} entradas")
    except (PckError, struct.error, OSError) as ex:
        sys.exit(f"surfaces.pck da origem ilegível ({ex}). Nada foi feito.")
    if os.path.abspath(caminho("jogo")).lower() == pasta.lower():
        sys.exit("A origem não pode ser a própria instalação com a interface. Nada foi feito.")
    exe_o, exe_j = os.path.join(pasta, "ElementClient.exe"), os.path.join(caminho("jogo"), "ElementClient.exe")
    if os.path.isfile(exe_o) and os.path.isfile(exe_j) and os.path.getsize(exe_o) != os.path.getsize(exe_j):
        print("Aviso: o ElementClient.exe da origem é diferente do da instalação com a interface "
              "(versões diferentes do cliente?).")
    arquivos = [surf, os.path.join(pasta, "interfaces.pck"), exe_o]
    return {a: carimbo(a) for a in arquivos if os.path.isfile(a)}


def conferir_origem_intacta(carimbos):
    for a, c in carimbos.items():
        if carimbo(a) != c:
            sys.exit(f"ATENÇÃO: {a} mudou durante a execução (o launcher estava atualizando?).")


# ================================================================ montagem em camadas

class Montagem:
    """pacote = base Yakuza ⊕ servidor ⊕ tema ⊖ sobras (ver DOCUMENTACAO.md)."""

    def __init__(self, origem=None):
        self.origem = os.path.abspath(origem) if origem else None
        self.carimbos = validar_origem(self.origem) if self.origem else {}
        self.base = Pck(caminho("base_pck"))
        self.base_if = Pck(caminho("interfaces_pck"))
        self.srv = Pck(os.path.join(self.origem, "surfaces.pck")) if self.origem else None
        self.srv_if = Pck(os.path.join(self.origem, "interfaces.pck")) \
            if self.origem and os.path.isfile(os.path.join(self.origem, "interfaces.pck")) else None
        self.surf = SV.Mescla(self.base)
        self.inter = SV.Mescla(self.base_if)
        self.rel = {"origem": self.origem, "assinatura": None, "novos": 0, "atlas": {}, "sempre": [],
                    "so_do_servidor": 0, "mapas_descartados": [], "sobras_surfaces": [], "sobras_interfaces": []}
        self.icones = {}

    def fechar(self):
        for p in (self.base, self.base_if, self.srv, self.srv_if):
            if p:
                p.close()

    def camada_servidor(self):
        if not self.srv:
            return None
        print(f"Camada do servidor ({self.origem})...")
        so = TEMA.get("servidor", {}).get("so_do_servidor", [])
        conflito = sorted(a["caminho"] for s in SLOTS for a in s["alvos"] if SV._casa(a["caminho"].lower(), so))
        if conflito:
            raise PckError("regra so_do_servidor atinge arquivos do tema: " + ", ".join(conflito[:10]))
        r = SV.montar_camada_servidor(self.surf, self.srv, TEMA.get("servidor", {}))
        self.icones = r.pop("_icones")
        self.rel.update({"assinatura": r["assinatura"], "novos": len(r["novos"]), "sempre": r["sempre"],
                         "atlas": {k: v for k, v in r["atlas"].items() if v["modo"] != "base"},
                         "so_do_servidor": len(r["so_do_servidor"]), "mapas_descartados": r["descartados"]})
        print(f"  arquivos novos do servidor: {len(r['novos'])}")
        if so:
            print(f"  mapas de instância: {len(r['so_do_servidor'])} do servidor, {len(r['descartados'])} descartados")
        for k, v in self.rel["atlas"].items():
            print(f"  iconlist_{k}: {v['modo']} (+{v['novos']} ícones)")
        print(f"  assinatura da camada: {r['assinatura'][:16]}…")
        self.mapas_eventos()
        return r["assinatura"]

    def mapas_eventos(self):
        """Mapas de instância editados, guardados no tema, no lugar dos que vêm do servidor."""
        cfg = TEMA["mapas"].get("eventos")
        if not cfg:
            return
        for nome in cfg["arquivos"]:
            p = os.path.join(PJ.INSTANCIAS, nome)
            if not os.path.isfile(p):
                raise PckError(f"mapa de evento não encontrado: {p}")
            with open(p, "rb") as f:
                self.surf.definir(f"surfaces\\ingame\\{nome}", f.read())
        print(f"  mapas de eventos do tema: {', '.join(cfg['arquivos'])}")

    def sobras(self):
        cfg = TEMA.get("sobras", {})
        protegidos_s = [a["caminho"].lower() for s in SLOTS for a in s["alvos"]]
        if TEMA.get("direcoes_minimapa"):
            protegidos_s.append(TEMA["direcoes_minimapa"]["arquivo"].lower())
        self.rel["sobras_surfaces"] = SV.remover_sobras(self.surf, cfg.get("surfaces", []), protegidos_s) \
            + self.rel["mapas_descartados"]
        import fnmatch
        protegidos_i = [self.base_if.name(e) for e in self.base_if.entries
                        if any(fnmatch.fnmatch(self.base_if.name(e), r["arquivos"].lower())
                               for r in TEMA.get("layout_texto", []))]
        do_srv = set(self.srv_if.names()) if self.srv_if else ()
        if cfg.get("xml_inalcancavel") and not do_srv:
            print("  aviso: sem a origem do servidor, a regra de layouts inalcançáveis não é aplicada")
        self.rel["sobras_interfaces"] = SV.remover_sobras(
            self.inter, cfg.get("interfaces", []), protegidos_i,
            xml_regra=bool(cfg.get("xml_inalcancavel") and do_srv),
            exe_path=os.path.join(caminho("jogo"), "ElementClient.exe"), do_servidor=do_srv)
        print(f"  sobras removidas: surfaces {len(self.rel['sobras_surfaces'])}, "
              f"interfaces {len(self.rel['sobras_interfaces'])}")

    def tema(self):
        print("Validando manifesto...")
        div = verificar_manifesto(self.surf, verbose=True)
        if div:
            sys.exit(f"{len(div)} divergência(s); nada foi gravado.")
        previa, pendentes, usados = {}, [], 0
        for s in SLOTS:
            arte_path = arte_do_slot(s)
            if not arte_path:
                pendentes.append(s["id"])
                continue
            arte = Image.open(arte_path)
            arte.load()
            dados, imagens = montar_alvos(s, arte, self.surf)  # originais lidos da mescla
            for k, v in dados.items():
                self.surf.definir(k, v)
            previa.update(imagens)
            usados += 1
        self.marcacoes(previa, pendentes)
        self.direcoes(previa)
        novos_if, relatorio = montar_layouts(self.inter)
        for k, v in novos_if.items():
            self.inter.definir(k, v)
        self.derivadas()
        self.cores_cla()
        print(f"  tema: {usados} slots, {len(novos_if)} layouts ajustados")
        for nome, n in relatorio:
            print(f"    {nome}: {n} ajuste(s)")
        if pendentes:
            print(f"  pendentes ({len(pendentes)}, mantida a arte da versão base): {', '.join(pendentes)}")
        return previa

    def derivadas(self):
        """Texturas feitas por código a partir de outra do pacote (tema.json -> texturas_derivadas): recorte, tamanho,
        opacidade e tela transparente. Ex.: os botões discretos da janela de grupo e o aviso de carta do minimapa."""
        for d in TEMA.get("texturas_derivadas", []):
            orig = self.surf.read_name(d["de"])
            im = abrir_imagem(orig).convert("RGBA")
            if d.get("recorte"):
                x0, y0, x1, y1 = d["recorte"]
                if not (0 <= x0 < x1 <= im.width and 0 <= y0 < y1 <= im.height):
                    sys.exit(f"texturas_derivadas: recorte {d['recorte']} fora de {d['de']} ({im.width}x{im.height}); "
                             "nada foi gravado.")
                im = im.crop((x0, y0, x1, y1))
            for r in d.get("remendos", []):
                im = remendar_colunas(im, r, d["de"])
            if d.get("tamanho"):
                im = im.resize(tuple(d["tamanho"]), Image.LANCZOS)
            if d.get("opacidade", 1) != 1:
                im.putalpha(im.getchannel("A").point(lambda v, o=d["opacidade"]: int(round(v * o))))
            if d.get("tela"):  # tela transparente maior, com a imagem no canto inferior direito
                tw, th = d["tela"]
                if not (isinstance(tw, int) and isinstance(th, int) and tw >= im.width and th >= im.height):
                    sys.exit(f"texturas_derivadas: tela {d['tela']} menor que a imagem de {d['de']} "
                             f"({im.width}x{im.height}); nada foi gravado.")
                tela = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
                tela.paste(im, (tw - im.width, th - im.height))
                im = tela
            self.surf.definir(d["para"].lower(), gravar(im, {"formato": d["para"].rsplit(".", 1)[1].lower()}, orig))
        if TEMA.get("texturas_derivadas"):
            print(f"  texturas derivadas: {len(TEMA['texturas_derivadas'])}")

    def cores_cla(self):
        """Peças e cores de texto aprovadas passam para o vermelho do clã (tema.json -> cores_cla). Por último, para
        partir da versão que já iria para o pacote. Relatório em saida\\cores_cla.json."""
        cfg = TEMA.get("cores_cla")
        if not cfg:
            return
        iguais_srv = set()  # layouts que hoje vão iguais aos do servidor: mudar a cor faz a interface substituí-los
        try:
            candidatos = [t["layout"].lower() for t in cfg.get("textos", [])] + \
                [n.lower() for n in CC.alvos_preservacao(self.inter, cfg)]
        except CC.CoresErro as ex:
            sys.exit(f"Cores do clã: {ex}; nada foi gravado.")
        if self.srv_if:
            for k in candidatos:
                if self.srv_if.find(k) is not None and self.inter.find(k) is not None \
                        and self.srv_if.read_name(k) == self.inter.read_name(k):
                    iguais_srv.add(k)
        try:
            uso = CC.janelas_por_textura(self.inter)
            CC.guardar_origens(self.surf, cfg, PASTA_ORIGENS_CORES, uso)
            rel = CC.aplicar(self.surf, self.inter, cfg, uso)
        except CC.CoresErro as ex:
            sys.exit(f"Cores do clã: {ex}; nada foi gravado.")
        rel["janelas_novas"] = sorted({t["layout"] for t in rel["textos"]
                                       if t["cores_trocadas"] and t["layout"].lower() in iguais_srv}
                                      | {n for n in rel["layouts_preservados"] if n.lower() in iguais_srv})
        if rel["janelas_novas"]:
            print(f"  aviso: janelas que passam a ser substituídas por causa da cor do texto ou das cópias originais: "
                  f"{', '.join(rel['janelas_novas'])}")
        self.rel["cores_cla"] = {"recoloridas": len(rel["pecas"]), "recusadas": len(rel["recusadas"])}
        with open(os.path.join(SAIDA, "cores_cla.json"), "w", encoding="utf-8") as f:
            json.dump({**rel, "data": agora()}, f, ensure_ascii=False, indent=1)
        trocas = sum(t["cores_trocadas"] for t in rel["textos"])
        print(f"  cores do clã: {len(rel['pecas'])} peça(s) recolorida(s), {trocas} cor(es) de texto; "
              f"{len(rel['preservadas'])} cópia(s) original(is) em {len(rel['layouts_preservados'])} janela(s) preservada(s)")
        if rel["recusadas"]:
            print(f"  AVISO: {len(rel['recusadas'])} peça(s) de cores_cla ficaram com a cor original "
                  f"(não aprovadas ou mudaram na origem); veja saida\\cores_cla.json e rode 'cores prancha'")

    def direcoes(self, previa):
        """Letras de direção do minimapa geradas por código (tema.json -> direcoes_minimapa)."""
        try:
            r = montar_direcoes(self.surf)
        except ErroDirecoes as ex:
            sys.exit(f"Direções do minimapa: {ex}; nada foi gravado.")
        if not r:
            return
        caminho_arq, dados, im = r
        self.surf.definir(caminho_arq, dados)
        previa[TEMA["direcoes_minimapa"]["arquivo"]] = im
        pv = os.path.join(SAIDA, "previa_direcoes_minimapa.png")
        fundo = Image.new("RGBA", im.size, (90, 110, 120, 255))
        fundo.alpha_composite(im)
        fundo.resize((im.width * 2, im.height * 2), Image.NEAREST).save(pv)
        print(f"  direções do minimapa: variante {TEMA['direcoes_minimapa']['variante_ativa']} "
              f"({im.width}x{im.height}); prévia: {pv}")

    def marcacoes(self, previa, pendentes):
        """Mapas: materiais no mapa detalhado e world bosses no mapa M."""
        cfg = TEMA.get("mapas", {})
        if not cfg:
            return
        print("Mapas:")
        rel = {}
        # 1) materiais
        novos, imgs = MP.aplicar_tiles(self.surf, PJ.TILES)
        for k, v in novos.items():
            self.surf.definir(k, v)
        rel["materiais_tiles"] = len(novos)
        ref = cfg["materiais"].get("referencia")
        ref_p = Pck(ref) if ref and os.path.isfile(ref) else None
        try:
            pv = MP.previa_materiais(imgs, ref_p, os.path.join(SAIDA, "previa_materiais.jpg"))
        finally:
            if ref_p:
                ref_p.close()
        if pv:
            print(f"  prévia: {pv}")
        # 2) world bosses
        cb = cfg["bosses"]
        with open(os.path.join(AQUI, cb["arquivo"]), encoding="utf-8") as f:
            bosses = json.load(f)
        marcadores, avisos_mk = marcadores_boss(cb["marcador_px"], cb["cores_tier"])
        for a in avisos_mk:
            print(f"  aviso: {a}")
        alvo = cb["alvo"]
        orig = self.surf.read_name(alvo)
        proibidas = [tuple(c["ret"]) for s in SLOTS if s["id"] == "selo" for a in s["alvos"]
                     if a["caminho"].lower() == alvo.lower() for c in a.get("cobrir", [])]
        base_im = MP.abrir(orig).convert("RGBA")
        reg_leg = []
        if cfg.get("legenda"):
            reg_leg = [MP.desenhar_legenda(base_im, cfg["legenda"], marcadores, cb)]
            proibidas += reg_leg
        try:
            im, regioes, avisos, erro = MP.desenhar_bosses(base_im, bosses, cb, marcadores, proibidas)
        except ValueError as ex:
            sys.exit(f"Mapa M: {ex}; nada foi gravado.")
        regioes = reg_leg + regioes
        novo, alinhadas = MP.editar_dds(orig, im, regioes)
        MP.conferir_fora(orig, novo, alinhadas)
        self.surf.definir(alvo.lower(), novo)
        previa[alvo] = MP.abrir(novo)
        print(f"  bosses: {len(bosses['bosses'])} no mapa M (erro do ajuste {erro:.1f} px)")
        for a in avisos:
            print(f"    aviso: {a}")
        pm = os.path.join(SAIDA, "previa_mapa_m.jpg")
        previa[alvo].convert("RGB").crop((250, 150, 800, 720)).resize((1100, 1140), Image.LANCZOS).save(pm, quality=90)
        print(f"  prévia: {pm}")
        rel["bosses"] = len(bosses["bosses"])
        with open(os.path.join(SAIDA, "mapas.json"), "w", encoding="utf-8") as f:
            json.dump(rel, f, ensure_ascii=False, indent=1)

    def gravar(self):
        for nome, mescla, conferir in (("surfaces.pck", self.surf, abrir_imagem),
                                       ("interfaces.pck", self.inter, conferir_xml)):
            destino = os.path.join(SAIDA, nome)
            tmp = destino + ".tmp"
            registro = {}
            print(f"Gravando {destino} ({len(mescla.ordem)} entradas)...", flush=True)
            modelo = self.base if nome == "surfaces.pck" else self.base_if
            n = gravar_novo(tmp, mescla.itens(registro), modelo)
            with Pck(tmp) as p:
                if p.count != n or n != len(registro):
                    raise PckError(f"{nome}: contagem divergente ({p.count} / {n} / {len(registro)})")
                base_p = self.base if nome == "surfaces.pck" else self.base_if
                removidas = set(self.rel["sobras_surfaces" if nome == "surfaces.pck" else "sobras_interfaces"])
                faltando = [base_p.name(e) for e in base_p.entries
                            if base_p.name(e) not in removidas and p.find(base_p.name(e)) is None]
                if faltando:
                    raise PckError(f"{nome}: entradas da base perdidas: {faltando[:5]}")
                for e in p.entries:
                    k = p.name(e)
                    d = p.read(e)
                    if SV.sha(d) != registro.get(k):
                        raise PckError(f"{nome}: conteúdo divergente em {k}")
            os.replace(tmp, destino)
            print(f"  conferido: {n} entradas relidas e iguais ao esperado "
                  f"(base {modelo.count} − sobras + novos)")

    def relatorio_json(self):
        p = os.path.join(SAIDA, "sincronizacao.json")
        if self.origem:
            import verificador as VF  # resumo do que a montagem não absorve sozinha (o verificador compara)
            resumo = {"interfaces": VF.resumo_interfaces(self.origem),
                      "efeitos_servidor": VF.resumo_efeitos_servidor(self.origem, carregar_json(
                          os.path.join("efeitos", "efeitos.json"))["arquivos"])}
            with open(p, "w", encoding="utf-8") as f:
                json.dump({**self.rel, "resumo": resumo, "data": agora()}, f, ensure_ascii=False, indent=2)
        elif os.path.exists(p):
            os.remove(p)


def avisar_receitas_divergentes():
    """Aviso (sem abortar) quando a mesma arma tem origem/modelo diferentes nas receitas completa e pública."""
    try:
        completa = {s["alvo"]: s for s in EL.SA.ler_receita(EL.SA.RECEITA)}
        publica = {s["alvo"]: s for s in EL.SA.ler_receita(EL.SA.RECEITA_PUBLICA)}
    except ValueError:
        return  # o erro da receita aparece na montagem
    for alvo, p in publica.items():
        c = completa.get(alvo)
        if c and (c.get("origem"), c.get("modelo")) != (p.get("origem"), p.get("modelo")):
            print(f"  aviso: a arma {alvo} tem origem/modelo diferentes em skins_armas.json e skins_armas_public.json")


def montar_elementos():
    """saida\\elements.data = base oficial + skins_armas.json. Aborta (sem tocar em saida) se a receita tiver erro."""
    print("Montando o elements.data (base oficial + skins_armas.json + torres_alcance.json + receitas extras)...")
    pasta_pcks = EL.pasta_pacotes(TEMA["caminhos"])
    so_skins = os.path.join(SAIDA, EL.PASTA_SO_SKINS)
    tmp_skins = so_skins + ".novo"
    if os.path.exists(tmp_skins):
        shutil.rmtree(tmp_skins)
    avisar_receitas_divergentes()
    try:
        # público primeiro (receita pública, sem o anel), numa pasta temporária; o so_skins só é trocado se o
        # completo também der certo
        info_skins = EL.montar(tmp_skins, pasta_pcks, receita=EL.SA.RECEITA_PUBLICA, mostrar=None, com_torres=False)
        info = EL.montar(SAIDA, pasta_pcks, mostrar=lambda s: print("  " + s.lstrip("\n")))
    except EL.ErroElementos as ex:
        shutil.rmtree(tmp_skins, ignore_errors=True)
        sys.exit(f"ERRO: {ex}")
    if os.path.exists(so_skins):
        shutil.rmtree(so_skins)
    os.replace(tmp_skins, so_skins)
    info["so_skins"] = {k: info_skins[k] for k in ("tamanho", "sha256", "assinatura")}
    print(f"  elements.data público (skins_armas_public.json, sem o anel): saida\\{EL.PASTA_SO_SKINS}\\{EL.NOME}, "
          f"skins {', '.join(str(s['alvo']) for s in info_skins['skins'])}, sha256 {info_skins['sha256'][:12]}…")
    t = info.get("torres")
    ext = [x.descrever(info[x.chave]) for x in EL.extras_registrados() if info.get(x.chave)]
    print(f"  elements.data (extras e jogo): base md5 {info['base']['md5'][:12]}…, "
          f"skins {', '.join(str(s['alvo']) for s in info['skins'])}, "
          + (f"{len(t['torres'])} torre(s) com anel, " if t else "")
          + "".join(f"{e}, " for e in ext)
          + f"sha256 {info['sha256'][:12]}…")
    if t:
        print(f"  extras: {t['pacote_apoio']['nome']} (sha256 {t['pacote_apoio']['sha256'][:12]}…) "
              f"e {len(t['soltos'])} arquivo(s) em saida\\{EL.PASTA_SOLTOS}\\ "
              f"(variante do anel: {t.get('variante', 'linha')})")
    return info


def assinatura_elementos():
    """Assinatura do elements.data atual (base + skins + torres e receitas extras, se estiverem ativas)."""
    return EL.assinatura_atual(pasta_pcks=EL.pasta_pacotes(TEMA["caminhos"]))


def empacotar(origem=None, montagem=None):
    if not origem and montagem is None:
        sys.exit("O empacotar precisa da origem do servidor, de onde vêm os mapas de instância. "
                 f"Use: empacotar --origem \"{caminho('origem_servidor')}\". Nada foi gravado.")
    conferir_entradas_locais()
    print(f"Conferindo a {descricao_base()}...")
    conferir_base()
    elementos_info = montar_elementos()
    m = montagem or Montagem(origem)
    m.rel["elementos"] = elementos_info
    try:
        if montagem is None:
            m.camada_servidor()
        m.sobras()
        previa = m.tema()
        m.gravar()
        m.rel["gfx"] = montar_gfx()
        m.relatorio_json()
        gerar_previas(previa)
        if m.icones:
            p = SV.previa_icones(m.icones, os.path.join(SAIDA, "previa_icones_novos.png"))
            if p:
                print(f"  prévia: {p}")
        if m.carimbos:
            conferir_origem_intacta(m.carimbos)
    finally:
        m.fechar()
    print(f"Pacotes prontos em {SAIDA}")
    return m.rel


def empacotar_rapido(slot_ids):
    """Troca só os alvos dos slots pedidos no saida\\surfaces.pck já montado (segundos em vez de minutos).
    Os originais vêm da versão base, como na montagem completa. Slots do modo 'editar' (selo dos mapas)
    dependem da camada do servidor e das marcações: use a montagem completa para eles."""
    destino = os.path.join(SAIDA, "surfaces.pck")
    if not os.path.isfile(destino):
        sys.exit("Ainda não há saida\\surfaces.pck. Rode 'empacotar' (completo) uma vez antes.")
    faltam = [x for x in slot_ids if x not in SLOT]
    if faltam:
        sys.exit(f"Slot(s) desconhecido(s): {', '.join(faltam)}")
    novos = {}
    with Pck(caminho("base_pck")) as base:
        for x in slot_ids:
            s = SLOT[x]
            if any(a.get("ajuste") == "editar" for a in s["alvos"]) or not s["alvos"]:
                sys.exit(f"{x}: este slot só entra pela montagem completa (empacotar sem --so). Nada foi gravado.")
            arte_path = arte_do_slot(s)
            if not arte_path:
                sys.exit(f"{x}: sem arte aprovada. Nada foi gravado.")
            for a in s["alvos"]:
                if base.find(a["caminho"]) is None:
                    sys.exit(f"{x}: {a['caminho']} não está na versão base; use a montagem completa.")
            arte = Image.open(arte_path)
            arte.load()
            dados, _imgs = montar_alvos(s, arte, base)
            novos.update(dados)
            print(f"  {x}: {len(dados)} arquivo(s)")
    tmp = destino + ".tmp"
    shutil.copyfile(destino, tmp)
    try:
        with Pck(tmp, "r+b") as p:
            contagem = p.count
            p.replace_files(novos)
        with Pck(tmp) as p:
            if p.count != contagem:
                raise PckError(f"contagem mudou ({contagem} -> {p.count})")
            for nome, dados in novos.items():
                lido = p.read_name(nome)
                if lido != dados:
                    raise PckError(f"conteúdo divergente em {nome}")
                abrir_imagem(lido)
        os.replace(tmp, destino)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    print(f"saida\\surfaces.pck atualizado ({len(novos)} arquivo(s) trocados, {contagem} entradas conferidas). "
          "Instale com: instalar_tema.bat")


def cmd_empacotar(args):
    if args.so:
        return empacotar_rapido(args.so)
    empacotar(args.origem)


# ================================================================ mapas (marcações)

def _marcador_grande(slot_id, px):
    """Arte aprovada do slot (sem o fundo verde), contida em (4px x 4px), ou None."""
    p = arte_do_slot(SLOT[slot_id]) if slot_id in SLOT else None
    if not p:
        return None
    arte = Image.open(p)
    arte.load()
    suj = recortar_sujeito(preparar_fonte(arte, SLOT[slot_id]))
    return conter_em(suj, px * 4, px * 4)


def marcador_boss(px):
    """Marcador aprovado (slot marcador_boss) em px x px, ou None."""
    g = _marcador_grande("marcador_boss", px)
    return reduzir_premultiplicado(g, (px, px)) if g is not None else None


def marcadores_boss(px, cores):
    """({tier: marcador px x px}, avisos). As bandanas de T2/T3 saem da recoloração da caveira aprovada;
    a Rainha usa a arte aprovada do slot marcador_rainha (coroa dourada) ou, sem ela, uma bandana dourada provisória."""
    avisos = []
    base = _marcador_grande("marcador_boss", px)
    if base is None:
        avisos.append("marcador_boss sem arte aprovada; usando o marcador provisório (losango) para todos os tiers")
        m = MP.marcador_padrao(px)
        return {t: m for t in MP.TIERS}, avisos
    rainha = _marcador_grande("marcador_rainha", px)
    if rainha is None:
        avisos.append("marcador_rainha (coroa dourada) sem arte aprovada; usando a bandana dourada provisória")
    grandes = MP.marcadores_por_tier(base, cores, rainha)
    return {t: reduzir_premultiplicado(im, (px, px)) for t, im in grandes.items()}, avisos


def cmd_mapas(args):
    cfg = TEMA["mapas"]
    if args.acao == "importar-tiles":
        cm = cfg["materiais"]
        de = os.path.abspath(args.de or cm["referencia"])
        srv = os.path.join(os.path.abspath(args.servidor or caminho("origem_servidor")), "surfaces.pck")
        antes = {p: (os.path.getsize(p), sha256(p)) for p in (de, srv)}
        with Pck(de) as ref, Pck(srv) as s:
            MP.importar_tiles(ref, s, PJ.TILES, cm)
        for p, v in antes.items():
            if (os.path.getsize(p), sha256(p)) != v:
                sys.exit(f"ATENÇÃO: {p} mudou durante a importação")
        print("Pacotes de referência e do servidor intactos.")
    elif args.acao == "bosses-v4":
        cb = cfg["bosses"]
        arq = os.path.join(AQUI, cb["arquivo"])
        with open(arq, encoding="utf-8") as f:
            bosses = json.load(f)
        with Pck(os.path.abspath(args.de or cb["referencia_world"])) as ref:
            im = MP.abrir(ref.read_name(cb["alvo"]))
        antes = [(b["x_v4"], b["y_v4"]) for b in bosses["bosses"]]
        MP.refinar_caveiras(im, bosses)
        for b, (x, y) in zip(bosses["bosses"], antes):
            print(f"  {b['nome']:22s} ({x:6.1f},{y:6.1f}) -> ({b['x_v4']:6.1f},{b['y_v4']:6.1f})")
        _M, erro = MP.ajuste_afim([p["v4"] for p in bosses["pontos_ref"]], [p["nos"] for p in bosses["pontos_ref"]])
        print(f"  erro do ajuste v4 -> nosso mapa: {erro:.1f} px")
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(bosses, f, ensure_ascii=False, indent=1)
        print(f"Atualizado: {arq}")
    elif args.acao == "recorte-cobertura":
        origem = os.path.abspath(args.origem or caminho("origem_servidor"))
        for slot in args.slots or sorted(coberturas_ia()):
            extrair_recorte_cobertura(slot, origem)


# ================================================================ efeitos (gfx.pck)

def carregar_efeitos():
    ef = EF.Efeitos(caminho("efeitos"))
    try:
        dados = ef.conferir()
    except EF.EfeitosErro as ex:
        sys.exit(f"{ex}\nNada foi gravado.")
    return ef, dados


def montar_gfx():
    """saida\\gfx.pck = gfx.pck da base + todos os efeitos da pasta (sempre). Reaproveita se nada mudou."""
    ef, dados = carregar_efeitos()
    resumo = ef.resumo()
    base_path = caminho("gfx_pck")
    base_sha = identidade_base()
    destino = os.path.join(SAIDA, "gfx.pck")
    cache_p = os.path.join(SAIDA, "gfx.json")
    grupos_txt = "; ".join(g + ": " + ", ".join(fs) for g, fs in resumo["grupos"].items()) or "nenhum"
    print(f"gfx.pck: base + {resumo['arquivos']} efeito(s) ({grupos_txt})")
    if os.path.isfile(cache_p) and os.path.isfile(destino):
        with open(cache_p, encoding="utf-8") as f:
            cache = json.load(f)
        if (cache.get("base") == base_sha and cache.get("efeitos", {}).get("assinatura") == resumo["assinatura"]
                and os.path.getsize(destino) == cache.get("tamanho") and sha256(destino) == cache.get("sha256")):
            print("  gfx.pck reaproveitado (base e efeitos sem mudança)")
            return {**cache, "reaproveitado": True}
    with Pck(base_path) as b:
        nomes = set(b.names())
        trocas = {k: d for k, (_, d) in dados.items() if k in nomes}
        novos = [(bruto, d) for k, (bruto, d) in dados.items() if k not in nomes]
        finais = nomes | set(dados)
        erros, avisos = EF.dependencias(dados, finais.__contains__)
        for nome, ref in avisos:
            print(f"  aviso: {nome.split(chr(92))[-1]} cita {ref}, que não está no gfx.pck (ignorado)")
        if erros:
            sys.exit("Efeitos citam texturas/efeitos que não existem no gfx.pck final:\n  "
                     + "\n  ".join(f"{n} -> {r}" for n, r in erros)
                     + "\nImporte-os para a pasta de efeitos. Nada foi gravado.")
        tmp = destino + ".tmp"
        print(f"  gravando {destino} ({len(trocas)} trocados, {len(novos)} novos)...", flush=True)
        n = gravar_com_trocas(tmp, b, trocas, novos)
        with Pck(tmp) as p:
            if p.count != n or n != b.count + len(novos):
                raise PckError(f"gfx.pck: contagem divergente ({p.count} / {n} / {b.count}+{len(novos)})")
            if set(p.names()) != finais:
                raise PckError("gfx.pck: entradas diferentes do esperado")
            for k, (_, d) in dados.items():
                if EF.sha(p.read_name(k)) != EF.sha(d):
                    raise PckError(f"gfx.pck: efeito com conteúdo divergente: {k}")
            import random
            resto = sorted(nomes - set(dados))
            amostra = random.Random(0).sample(resto, min(3000, len(resto)))
            for k in amostra:
                if p.read_name(k) != b.read_name(k):
                    raise PckError(f"gfx.pck: entrada da base alterada: {k}")
    os.replace(tmp, destino)
    cache = {"base": base_sha, "efeitos": resumo, "sha256": sha256(destino), "tamanho": os.path.getsize(destino),
             "avisos": [f"{n} -> {r}" for n, r in avisos], "data": agora()}
    with open(cache_p, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    print(f"  conferido: {n} entradas (base {n - len(novos)} + {len(novos)} novos), "
          f"{len(dados)} efeitos e {len(amostra)} entradas da base relidas")
    return {**cache, "reaproveitado": False}


def cmd_elementos(args):
    if args.acao == "importar":
        pasta = args.de or caminho("elements_oficial")
        print(f"Importando o elements.data oficial de {pasta}...")
        try:
            meta, mudou = EL.importar(pasta)
        except EL.ErroElementos as ex:
            sys.exit(f"ERRO: {ex}")
        if mudou:
            print(f"Base atualizada: {EL.BASE}")
            if meta.get("md5_anterior"):
                print(f"  md5 anterior: {meta['md5_anterior']}")
        else:
            print("A base já é igual a esse arquivo; nada foi regravado.")
        print(f"  md5 {meta['md5']}  ({meta['tamanho']} bytes, arquivo de {meta.get('data_arquivo', '?')})")
        importar_base_apoio(pasta)


def importar_base_apoio(pasta):
    """Base do pacote de apoio das torres (extras), se a receita das torres existir."""
    try:
        import torres as TR
        nome = TR.ler_receita()["pacote_apoio"]
    except (ValueError, KeyError):
        return
    try:
        meta, mudou = EL.importar_apoio(pasta, nome)
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex}")
    print(f"Pacote de apoio das torres ({nome}): " + ("base atualizada" if mudou else "base já igual; nada regravado")
          + f", sha256 {meta['sha256'][:12]}… ({meta['tamanho']} bytes)")


def cmd_base(args):
    """Pacote de dados da base (base.py): gerar, recriar e conferir. Só lê o servidor e a base de partida."""
    import base as BS
    origem = args.origem or caminho("elements_oficial")
    try:
        if args.acao == "gerar":
            de = os.path.abspath(args.de or pasta_versao(TEMA.get("versao_base") or "v0.1.0"))
            if not all(os.path.isfile(os.path.join(de, p)) for p in BS.PACOTES):
                sys.exit(f"Faltam os pacotes da base de partida em {de}. Nada foi gravado.")
            publicadas = versoes_publicadas()
            if not publicadas:
                sys.exit("Nenhuma versão publicada. Nada foi gravado.")
            v = publicadas[-1]
            esperada = (ler_versao(v).get("servidor") or {}).get("assinatura")
            destino = PJ.BASE_DADOS
            if os.path.isdir(destino) and os.listdir(destino) and not args.substituir:
                sys.exit(f"Já existe um pacote de dados em {destino}; use --substituir. Nada foi gravado.")
            # 1) montagem com a base de partida, registrando cada entrada da base cujo conteúdo é lido
            lidas = {p: set() for p in BS.PACOTES}
            mapa = {os.path.normcase(os.path.join(de, p)): p for p in BS.PACOTES}
            ler_original = Pck.read

            def ler_registrando(self, entry):
                p = mapa.get(os.path.normcase(os.path.abspath(self.path)))
                if p:
                    lidas[p].add(self.name(entry))
                return ler_original(self, entry)

            _BASE_FORCADA[:] = [de]
            Pck.read = ler_registrando
            try:
                m = Montagem(origem)
                try:
                    ass = m.camada_servidor()
                except BaseException:
                    m.fechar()
                    raise
                if ass != esperada:
                    m.fechar()
                    sys.exit(f"O servidor em {origem} não tem a assinatura da {v} ({(esperada or '?')[:16]}…); "
                             "o pacote de dados só pode ser gerado com o servidor de referência. Nada foi gravado.")
                print(f"Montando com a base de partida ({de}) para comparar...")
                empacotar(montagem=m)
            finally:
                Pck.read = ler_original
                _BASE_FORCADA.clear()
            # 2) alvos de slot que só usam o formato e o tamanho do original continuam como molde
            so_formato = {a["caminho"].lower() for s in SLOTS for a in s["alvos"]
                          if a.get("ajuste") in ("cobrir", "quadros")
                          or (a.get("ajuste") == "conter" and a.get("regiao", "tudo") != "auto")}
            extra = {g.lower() for g in (TEMA.get("base") or {}).get("guardar", [])}
            guardar = {p: (n - so_formato) | extra for p, n in lidas.items()}
            if os.path.isdir(destino) and os.listdir(destino):
                ant = os.path.join(PJ.SAIDA, f"base_dados_anterior_{datetime.datetime.now():%Y%m%d_%H%M%S}")
                shutil.move(destino, ant)
                print(f"Pacote de dados anterior movido para {ant}")
            finais = {p: os.path.join(SAIDA, p) for p in PACOTES_TEMA}
            print(f"Gerando o pacote de dados da base (servidor da {v})...")
            rel = BS.gerar(de, origem, finais, destino, ass, v, guardar=guardar)
            for p in rel:
                rel[p]["lidas_pela_montagem"] = len(lidas[p])
            with open(os.path.join(SAIDA, "base_relatorio.json"), "w", encoding="utf-8") as f:
                json.dump(rel, f, ensure_ascii=False, indent=1)
            tot = sum(os.path.getsize(os.path.join(destino, n)) for n in os.listdir(destino))
            print(f"Pacote de dados em {destino}: {tot / 1e6:.1f} MB")
            antigas = [n for r in rel.values() for n in r["antes_das_edicoes"]]
            print(f"  texturas de antes das edições do tema: {len(antigas)} "
                  f"(lista em {os.path.join(SAIDA, 'base_relatorio.json')})")
        elif args.acao == "recriar":
            print(f"Recriando a base em {PJ.SAIDA_BASE}...")
            r = BS.recriar(PJ.BASE_DADOS, origem, PJ.SAIDA_BASE, forcar=args.forcar)
            print("  reaproveitada (servidor e dados sem mudança)" if r["reaproveitada"] else "  pronta")
            for a in r["avisos"]:
                print(f"  aviso: {a}")
        else:
            meta = BS.conferir(PJ.BASE_DADOS)
            print(f"Pacote de dados conferido: {len(meta['arquivos'])} arquivos (servidor da "
                  f"{meta['servidor']['versao']}, gerado em {meta['gerado_em']}).")
            mud = BS.comparar_servidor(PJ.BASE_DADOS, origem)
            print(f"Entradas da base iguais ao servidor que mudaram nele: {len(mud)}")
            for p, n, o in mud[:50]:
                print(f"  {p}: {n} ({o})")
    except (BS.ErroBase, PckError) as ex:
        sys.exit(f"ERRO: {ex}. Nada foi alterado.")


def cmd_efeitos(args):
    ef = EF.Efeitos(caminho("efeitos"))
    if args.acao == "listar":
        linhas, ok = ef.listar()
        print("\n".join(linhas))
        if not ok:
            sys.exit("Há arquivos ausentes ou alterados na pasta de efeitos.")
        return
    origem = os.path.abspath(args.de)
    antes = (os.path.getsize(origem), sha256(origem))
    try:
        feitos = ef.importar(origem, args.grupo, args.feature, args.caminhos)
    except EF.EfeitosErro as ex:
        sys.exit(str(ex))
    if (os.path.getsize(origem), sha256(origem)) != antes:
        sys.exit(f"ATENÇÃO: o pacote de origem mudou durante a importação: {origem}")
    for n in feitos:
        print(f"  importado [{args.grupo}/{args.feature}] {n}")
    print(f"{len(feitos)} arquivo(s) importado(s); pacote de origem intacto. "
          f"Assinatura dos efeitos: {ef.assinatura()[:16]}…")


def gerar_previas(imagens):
    carreg = [(k, v) for k, v in imagens.items() if "载入" in k]
    if carreg:
        ordem = {"1024": 0, "1280": 1, "16-9": 2}
        def chave_c(kv):
            m = re.search(r"载入(1024|1280|16-9)-(\d+)", kv[0])
            return (int(m.group(2)), ordem[m.group(1)])
        carreg.sort(key=chave_c)
        tw, th = 320, 256
        cols = 6
        rows = (len(carreg) + cols - 1) // cols
        folha = Image.new("RGB", (cols * (tw + 6), rows * (th + 22)), (20, 20, 20))
        d = ImageDraw.Draw(folha)
        for i, (k, im) in enumerate(carreg):
            t = im.convert("RGB")
            t.thumbnail((tw, th))
            x, y = (i % cols) * (tw + 6), (i // cols) * (th + 22)
            folha.paste(t, (x, y + 20))
            rotulo(d, (x + 2, y + 2), k.split("\\")[-1])
        p = os.path.join(SAIDA, "previa_carregamento.jpg")
        folha.save(p, quality=85)
        print(f"  prévia: {p}")
    mapas = [(k, v) for k, v in imagens.items() if "\\ingame\\" in k.lower()]
    if mapas:
        tw = 620
        folha = Image.new("RGB", (2 * (tw + 8), ((len(mapas) + 1) // 2) * (round(tw * 0.75) + 26)), (20, 20, 20))
        d = ImageDraw.Draw(folha)
        for i, (k, im) in enumerate(mapas):
            t = im.convert("RGB").crop((0, 128, 1024, 896)).resize((tw, round(tw * 0.75)), Image.LANCZOS)
            x, y = (i % 2) * (tw + 8), (i // 2) * (round(tw * 0.75) + 26)
            folha.paste(t, (x, y + 22))
            rotulo(d, (x + 2, y + 4), k.split("\\")[-1])
        p = os.path.join(SAIDA, "previa_mapas.jpg")
        folha.save(p, quality=88)
        print(f"  prévia: {p}")
    outros = [(k, v) for k, v in imagens.items() if "载入" not in k and "\\ingame\\" not in k.lower()]
    if outros:
        W, x, y, rowh, pos = 1600, 0, 0, 0, []
        for k, im in outros:
            esc = 3 if im.width <= 80 else 1
            w, h = im.width * esc, im.height * esc
            if x + w > W:
                x, y, rowh = 0, y + rowh + 24, 0
            pos.append((x, y, esc)); x += w + 12; rowh = max(rowh, h)
        folha = Image.new("RGBA", (W, y + rowh + 30), (35, 35, 35, 255))
        d = ImageDraw.Draw(folha)
        for (k, im), (x, y, esc) in zip(outros, pos):
            if esc > 1:
                im = im.resize((im.width * esc, im.height * esc), Image.NEAREST)
            folha.alpha_composite(im, (x, y + 18))
            rotulo(d, (x, y + 2), k.split("\\")[-1])
        p = os.path.join(SAIDA, "previa_paineis.png")
        folha.save(p)
        print(f"  prévia: {p}")


# ================================================================ calibração

def tela_grade(w, h):
    im = Image.new("RGB", (w, h), (30, 30, 30))
    d = ImageDraw.Draw(im)
    passo = h * 0.025
    fonte = ImageFont.truetype("arialbd.ttf", max(12, int(passo * 0.7)))
    for i in range(40):
        y1 = h - round(i * passo)
        y0 = h - round((i + 1) * passo)
        cor = (200, 30, 30) if i % 2 else (60, 60, 160)
        d.rectangle((0, y0, w, y1 - 1), fill=cor)
        txt = f"{i * 2.5:.1f}%"
        for x in (10, w // 2 - 40, w - 120):
            d.text((x, y0 + 1), txt, fill="white", font=fonte, stroke_width=2, stroke_fill="black")
    d.text((w // 2, h * 0.3), f"CALIBRACAO {w}x{h}", fill="white", font=ImageFont.truetype("arialbd.ttf", 48),
           anchor="mm", stroke_width=3, stroke_fill="black")
    return im


def cmd_calibrar(args):
    conferir_base()
    novos = {}
    with Pck(caminho("base_pck")) as base:
        for s in SLOTS:
            if s["grupo"] != "carregamento":
                continue
            for a in s["alvos"]:
                im = tela_grade(a["largura"], a["altura"])
                if args.com_cupom:
                    im = aplicar_cupom(im)
                novos[a["caminho"].lower()] = gravar(im, a, base.read_name(a["caminho"]))
                if s["id"] == "carregamento_01":
                    im.convert("RGB").save(os.path.join(SAIDA, f"calibracao_{a['largura']}x{a['altura']}.jpg"))
    destino = os.path.join(SAIDA, "surfaces_calibracao.pck")
    print(f"Montando {destino} ({len(novos)} telas-grade)...")
    montar_pacote(destino, novos)
    print("Pronto. Instale com: python tema_yakuza.py instalar --pacote saida\\surfaces_calibracao.pck")


# ================================================================ instalar / restaurar

def jogo_aberto():
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ElementClient.exe", "/FO", "CSV", "/NH"],
                           capture_output=True, timeout=30)
    except Exception as ex:
        sys.exit(f"Não consegui verificar se o jogo está aberto ({ex}). Nada foi copiado.")
    out = r.stdout.decode("ascii", "replace").lower()
    return '"elementclient.exe"' in out


MIN_ENTRADAS = {"surfaces.pck": 1000, "interfaces.pck": 100, "gfx.pck": 10000}


def validar_pck(path, minimo=None):
    nome = os.path.basename(path).lower()
    minimo = minimo or MIN_ENTRADAS.get(nome, 100)
    try:
        with Pck(path) as p:
            if p.count < minimo:
                raise PckError(f"só {p.count} entradas")
    except (PckError, struct.error, OSError) as ex:
        sys.exit(f"Pacote inválido: {path} ({ex}). Nada foi copiado.")


# nome no tema (saida\, distribuicao\vX.Y.Z\) -> caminho relativo na pasta do jogo: EL.destino_no_jogo
AUX_SKINS = ("elements.data.skins_original", "elements.data.skins_estado.json")  # do skins_armas.py aplicar


def validar_arquivo(path, nome):
    if nome == EL.NOME:
        try:
            EL.validar(path)
        except EL.ErroElementos as ex:
            sys.exit(f"Arquivo inválido: {ex}. Nada foi copiado.")
    elif nome.startswith(EL.PASTA_SOLTOS + os.sep):
        if os.path.getsize(path) == 0:  # soltos das torres (.gfx, textura): o hash é conferido na versão
            sys.exit(f"Arquivo vazio: {path}. Nada foi copiado.")
    else:
        validar_pck(path, MIN_ENTRADAS.get(nome))


def limpar_aux_skins(jogo):
    """O tema passou a ser o dono do elements.data: remove o original/estado do skins_armas.py aplicar."""
    for n in AUX_SKINS:
        p = os.path.join(jogo, "data", n)
        if os.path.exists(p):
            os.remove(p)
            print(f"  removido auxiliar do skins_armas.py: data\\{n}")


def instalar_pacotes(origens, rotulo_txt):
    """Copia {nome: origem} para a pasta do jogo (destino = EL.destino_no_jogo(nome)) de forma 'transacional':
    1) copia tudo como <destino>.novo e confere o hash; 2) troca cada um guardando <destino>.anterior;
    3) se algo falhar, devolve os anteriores. O jogo nunca fica com arquivos misturados."""
    jogo = caminho("jogo")
    if not os.path.isdir(jogo):
        sys.exit(f"Pasta do jogo não encontrada: {jogo}")
    if jogo_aberto():
        sys.exit("O jogo (ElementClient.exe) está aberto. Feche o jogo e rode de novo. Nada foi copiado.")
    for nome, origem in origens.items():
        if not os.path.isfile(origem):
            sys.exit(f"Arquivo não encontrado: {origem}. Nada foi copiado.")
        validar_arquivo(origem, nome)
    com_elementos = EL.NOME in origens
    hashes = {n: sha256(o) for n, o in origens.items()}
    no_jogo = {n: os.path.join(jogo, EL.destino_no_jogo(n)) for n in origens}
    iguais = [n for n, o in origens.items()
              if os.path.isfile(no_jogo[n]) and os.path.getsize(no_jogo[n]) == os.path.getsize(o)
              and sha256(no_jogo[n]) == hashes[n]]
    for n in iguais:
        print(f"  {n} já atualizado (mesmo hash no jogo); não será copiado")
    origens = {n: o for n, o in origens.items() if n not in iguais}
    if not origens:
        if com_elementos:
            limpar_aux_skins(jogo)
        print(f"Nada a copiar: o jogo já está com {rotulo_txt}.")
        return
    total = sum(os.path.getsize(o) for o in origens.values())
    livre = shutil.disk_usage(jogo).free
    if livre < total + 200 * 2**20:
        sys.exit(f"Espaço insuficiente em {jogo}: {livre / 2**30:.2f} GB livres. Nada foi copiado.")
    if livre < TEMA["espaco_minimo_gb"] * 2**30:
        print(f"Aviso: pouco espaço livre ({livre / 2**30:.2f} GB).")
    destinos = {n: no_jogo[n] for n in origens}
    for dst in destinos.values():
        os.makedirs(os.path.dirname(dst), exist_ok=True)
    print(f"Copiando {rotulo_txt} para o jogo ({', '.join(origens)})...")

    # 1) cópias .novo
    novos = []
    try:
        for n, origem in origens.items():
            tmp = destinos[n] + ".novo"
            novos.append(tmp)
            shutil.copyfile(origem, tmp)
            if sha256(tmp) != hashes[n]:
                raise OSError(f"cópia de {n} corrompida (hash diferente)")
    except Exception as ex:
        for t in novos:
            if os.path.exists(t):
                os.remove(t)
        sys.exit(f"Falha ao copiar ({ex}). Os pacotes do jogo não foram alterados.")

    # 2) troca, guardando os anteriores
    trocados = []
    try:
        for n in origens:
            dst = destinos[n]
            if os.path.exists(dst):
                os.replace(dst, dst + ".anterior")
            trocados.append(n)
            os.replace(dst + ".novo", dst)
    except Exception as ex:
        for n in reversed(trocados):
            dst = destinos[n]
            if os.path.exists(dst + ".anterior"):
                os.replace(dst + ".anterior", dst)
        for t in novos:
            if os.path.exists(t):
                os.remove(t)
        sys.exit(f"Falha na troca ({ex}). Os pacotes anteriores do jogo foram devolvidos.")

    # 3) confere e limpa
    for n in origens:
        dst = destinos[n]
        if sha256(dst) != hashes[n]:
            sys.exit(f"ATENÇÃO: {n} do jogo não confere com a origem após a cópia. "
                     f"O anterior está em {dst}.anterior.")
        if os.path.exists(dst + ".anterior"):
            os.remove(dst + ".anterior")
        print(f"  conferido: {n} ({os.path.getsize(dst)} bytes, sha256 {hashes[n][:12]}…)")
    if com_elementos:
        limpar_aux_skins(jogo)


def logo_cla_configurado():
    """(ícone RGBA, nome do ícone no atlas, info para o versao.json) do logo do tema.json -> logo_cla."""
    import trocar_logo_cla as L
    cfg = TEMA["logo_cla"]
    imagem = os.path.join(PJ.LOGO, cfg["imagem"])
    if not os.path.isfile(imagem):
        sys.exit(f"Logo do clã não encontrado: {imagem}")
    icone = L.make_icon(imagem)
    info = {"imagem": os.path.basename(imagem), "cla": cfg["cla"], "servidor": cfg["servidor"],
            "sha256_icone": hashlib.sha256(icone.tobytes()).hexdigest()}
    return icone, f"{cfg['servidor']}_{cfg['cla']}.dds", info


def nome_logo():
    return os.path.basename(TEMA["logo_cla"]["imagem"].replace("\\", "/"))


def reaplicar_logo(aplicar=False):
    """Invalida o backup antigo do script de logo (o pacote mudou) e, só com --logo-cla, aplica o logo."""
    jogo = caminho("jogo")
    for n in ("surfaces.pck.bak", "surfaces.pck.logo.json"):
        p = os.path.join(jogo, n)
        if os.path.exists(p):
            os.remove(p)
            print(f"  removido backup antigo do script de logo: {n}")
    if not aplicar:
        print(f"Logo do clã: não aplicado (o jogo mostra o emblema do pacote; use --logo-cla para aplicar o {nome_logo()}).")
        return
    script = caminho("script_logo")
    if not os.path.isfile(script):
        print(f"Aviso: script de logo não encontrado ({script}); logo não reaplicado.")
        return
    print("Reaplicando o logo do clã (trocar_logo_cla.py)...")
    r = subprocess.run([sys.executable, "-X", "utf8", script, "--jogo", jogo], cwd=os.path.dirname(script))
    if r.returncode != 0:
        print("Aviso: o script de logo falhou; o tema está instalado, mas sem o logo personalizado.")


def cmd_instalar(args):
    if args.pacote:  # ex.: pacote de calibração (só surfaces.pck)
        origens = {"surfaces.pck": os.path.abspath(args.pacote)}
    else:
        try:
            info = EL.ler_info_saida(SAIDA)
        except EL.ErroElementos as ex:
            sys.exit(f"ERRO: {ex} Nada foi copiado.")
        origens = {n: os.path.join(SAIDA, n) for n in ARQUIVOS_TEMA + tuple(EL.arquivos_extras(info))}
        # o empacotar não grava trees.pck: vai o da versão base, o mesmo que o publicar põe em toda versão
        origens["trees.pck"] = pacote_base("trees.pck")[0]
    instalar_pacotes(origens, "arquivos de saida" if not args.pacote else os.path.basename(args.pacote))
    reaplicar_logo(args.logo_cla)
    print("Tema instalado.")


def arquivos_da_versao(meta):
    """Arquivos que a versão instala: os 4 pacotes (inclusive o trees.pck) + o elements.data, se a versão tiver,
    + o pacote de apoio e os soltos das torres, se ela tiver o anel."""
    el = meta.get("elementos")
    return PACOTES + (((EL.NOME,) + tuple(EL.arquivos_extras(el))) if el else ())


def instalar_versao(versao):
    """Confere e instala uma versão publicada (pacotes + elements.data, se houver)."""
    meta = conferir_versao(versao, arquivos_da_versao(ler_versao(versao)))
    instalar_pacotes({n: caminho_arquivo_versao(versao, n) for n in arquivos_da_versao(meta)},
                     f"versão {versao}")
    el = meta.get("elementos")
    if not (el or {}).get("torres"):
        avisar_restos_torres()
    if not el:
        print(f"  Aviso: a {versao} não tem elements.data; o data\\elements.data do jogo não foi alterado.")
    else:
        base = EL.ler_base_json()
        if base and base.get("md5") != el["base"]["md5"]:
            print(f"  Aviso: o elements.data da {versao} foi montado sobre outra base oficial "
                  f"(md5 {el['base']['md5'][:12]}…; a base atual do tema é {base['md5'][:12]}…). "
                  "Ele pode estar mais velho que o do servidor: rode 'sincronizar' para remontar.")
    return meta


def avisar_restos_torres():
    """Versão sem o anel: os .ecm extras do pacote de apoio e os soltos ficam no jogo, sem efeito (não são apagados)."""
    try:
        import torres as TR
        r = TR.ler_receita()
        rec_apoio, pasta_apoio = r["pacote_apoio"], TR.norm(r["pasta_apoio"]) + "\\"
        soltos = [TR.norm(r["efeito"]["pasta_gfx"]), TR.norm(r["efeito"]["pasta_textura"])]
    except (ValueError, KeyError):
        return
    jogo = caminho("jogo")
    restos = [s for s in soltos if os.path.isdir(os.path.join(jogo, s))]
    p = os.path.join(jogo, rec_apoio)
    if os.path.isfile(p):
        try:
            with Pck(p) as pk:
                if any(n.startswith(pasta_apoio) for n in pk.names()):
                    restos.append(f"{rec_apoio} ({pasta_apoio}*.ecm)")
        except (PckError, OSError, struct.error):
            pass
    if restos:
        print("  Aviso: esta versão não tem o anel das torres. Ficaram no jogo, sem efeito (só os .ecm do anel "
              "os usam): " + "; ".join(restos))


def cmd_restaurar(args):
    publicadas = versoes_publicadas()
    if not args.versao and not publicadas:
        sys.exit("Nenhuma versão publicada em distribuicao. Nada foi feito.")
    versao = args.versao or publicadas[-1]
    print(f"Conferindo a versão {versao}...")
    instalar_versao(versao)
    reaplicar_logo(args.logo_cla)
    print(f"Versão {versao} restaurada.")


# ================================================================ main

def main():
    sys.stdout.reconfigure(line_buffering=True)
    try:
        EL.carregar_extras([_absoluto(c) for c in LOCAL.get("extras_tema") or []])
    except EL.ErroElementos as ex:
        sys.exit(f"ERRO: {ex}. Nada foi feito.")
    for d in (GERADA, APROVADA, SAIDA):
        os.makedirs(d, exist_ok=True)
    ap = argparse.ArgumentParser(description="Tema YAKUZA (surfaces.pck + interfaces.pck + gfx.pck)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verificar")
    v.add_argument("--origem", help="pasta do PW original para validar contra a base combinada com o servidor")
    v.set_defaults(f=cmd_verificar)
    sn = sub.add_parser("sincronizar", help="puxa do servidor o que o tema não personaliza")
    sn.add_argument("--origem", help="pasta do PW original intocado (padrão: caminhos.origem_servidor do tema.json)")
    sn.add_argument("--logo-cla", action="store_true", help="usa/publica a versão com o logo do clã embutido")
    sn.set_defaults(f=cmd_sincronizar)
    vs = sub.add_parser("verificar-servidor", help="diz se uma atualização do servidor pede reinstalar ou versão nova")
    vs.add_argument("--origem", help="instalação original do servidor (padrão: caminhos.elements_oficial)")
    vs.set_defaults(f=cmd_verificar_servidor)
    g = sub.add_parser("gerar")
    g.add_argument("slots", nargs="*")
    g.add_argument("--todos", action="store_true", help="todos os slots sem arte aprovada")
    g.add_argument("--novos", action="store_true", help="com --todos: só slots sem nenhuma versão")
    g.add_argument("--grupo", choices=["carregamento", "painel", "icone"])
    g.add_argument("--sim", action="store_true", help="não pedir confirmação")
    g.add_argument("--variantes", action="store_true", help="uma geração por variante do slot (opções para escolha)")
    g.add_argument("--so", nargs="+", help="com --variantes: só estas variantes (ids)")
    g.set_defaults(f=cmd_gerar)
    pr = sub.add_parser("prancha")
    pr.add_argument("--opcoes", metavar="SLOT", help="prancha de opções de um slot: tamanho real + ampliado")
    pr.set_defaults(f=cmd_prancha)
    a = sub.add_parser("aprovar")
    a.add_argument("slot")
    a.add_argument("versao", type=int)
    a.set_defaults(f=cmd_aprovar)
    ep = sub.add_parser("empacotar")
    ep.add_argument("--origem", help="inclui a camada do servidor lida desta pasta do PW original")
    ep.add_argument("--so", nargs="+", metavar="SLOT",
                    help="modo rápido: troca só os arquivos destes slots no saida/surfaces.pck já montado")
    ep.set_defaults(f=cmd_empacotar)
    c = sub.add_parser("calibrar")
    c.add_argument("--com-cupom", action="store_true", help="desenha também a faixa atual do cupom")
    c.set_defaults(f=cmd_calibrar)
    mm = sub.add_parser("minimapas", help="prévia dos tamanhos do minimapa do instalador (não muda os pacotes)")
    mm.add_argument("--versao", help="versão publicada de onde parte (padrão: a atual)")
    mm.set_defaults(f=cmd_minimapas)
    co_ = sub.add_parser("cores", help="peças recoloridas para o vermelho do clã (tema.json -> cores_cla)")
    cos = co_.add_subparsers(dest="cores_cmd", required=True)
    cos.add_parser("prancha", help="antes e depois das peças (origens da última montagem)").set_defaults(
        f=cmd_cores_prancha)
    coa = cos.add_parser("aprovar", help="grava a aprovação das peças (impressão digital)")
    coa.add_argument("--todas", action="store_true")
    coa.add_argument("--grupo", nargs="+", choices=["botoes", "detalhes", "entrada"])
    coa.add_argument("--caminho", nargs="+")
    coa.set_defaults(f=cmd_cores_aprovar)
    i = sub.add_parser("instalar")
    i.add_argument("--pacote")
    i.add_argument("--logo-cla", action="store_true", help="aplica o logo do clã (tema.json -> logo_cla) após instalar")
    i.set_defaults(f=cmd_instalar)
    r = sub.add_parser("restaurar")
    r.add_argument("--versao", help="versão publicada em distribuicao (padrão: a última publicada)")
    r.add_argument("--logo-cla", action="store_true", help="aplica o logo do clã após restaurar")
    r.set_defaults(f=cmd_restaurar)
    sub.add_parser("versionar").set_defaults(f=cmd_versionar)
    mp_ = sub.add_parser("mapas", help="marcações dos mapas (materiais e bosses)")
    mps = mp_.add_subparsers(dest="acao", required=True)
    x = mps.add_parser("importar-tiles", help="importa os tiles do mapa detalhado (materiais) de uma interface de referência")
    x.add_argument("--de", help="surfaces.pck de referência (padrão: tema.json -> mapas.materiais.referencia)")
    x.add_argument("--servidor", help="pasta do PW original (padrão: caminhos.origem_servidor)")
    x = mps.add_parser("bosses-v4", help="refina as posições dos bosses no world.dds da referência")
    x.add_argument("--de", help="surfaces.pck da referência (padrão: mapas.bosses.referencia_world)")
    x = mps.add_parser("recorte-cobertura",
                       help="extrai do mapa do servidor o recorte de referência das coberturas por IA (e o hash)")
    x.add_argument("slots", nargs="*", help="slots de cobertura (padrão: todos)")
    x.add_argument("--origem", help="pasta do PW original (padrão: caminhos.origem_servidor)")
    mp_.set_defaults(f=cmd_mapas)
    ef = sub.add_parser("efeitos", help="efeitos personalizados do gfx.pck (pasta efeitos\\)")
    efs = ef.add_subparsers(dest="acao", required=True)
    efs.add_parser("listar", help="mostra grupos/features/arquivos e confere os hashes")
    efi = efs.add_parser("importar", help="copia entradas de um .pck para um grupo da pasta de efeitos")
    efi.add_argument("--de", required=True, help="pacote de origem (só leitura), ex.: ...\\gfx.pck")
    efi.add_argument("--grupo", required=True, help="ex.: referencia")
    efi.add_argument("--feature", required=True, help="ex.: atordoamento")
    efi.add_argument("caminhos", nargs="+", help="caminhos no pacote, ex.: gfx\\策划联入\\状态效果\\震晕.gfx")
    ef.set_defaults(f=cmd_efeitos)
    el_ = sub.add_parser("elementos", help="elements.data do tema (base oficial + skins_armas.json)")
    els = el_.add_subparsers(dest="acao", required=True)
    eli = els.add_parser("importar", help="copia o data\\elements.data oficial para tema_yakuza\\elementos\\")
    eli.add_argument("--de", help="pasta do PW com o elements.data oficial (padrão: caminhos.elements_oficial)")
    el_.set_defaults(f=cmd_elementos)
    bs_ = sub.add_parser("base", help="pacote de dados da base (diferença do servidor) e base recriada")
    bss = bs_.add_subparsers(dest="acao", required=True)
    bsg = bss.add_parser("gerar", help="gera entradas\\base\\dados a partir da base de partida (servidor de referência)")
    bsg.add_argument("--de", help="pasta com os 4 pacotes da base de partida (padrão: distribuicao\\publica\\v0.1.0)")
    bsg.add_argument("--origem", help="instalação do servidor (padrão: caminhos.elements_oficial)")
    bsg.add_argument("--substituir", action="store_true", help="troca um pacote de dados que já existe")
    bsr = bss.add_parser("recriar", help="recria saida\\base a partir do servidor e do pacote de dados")
    bsr.add_argument("--origem", help="instalação do servidor (padrão: caminhos.elements_oficial)")
    bsr.add_argument("--forcar", action="store_true", help="recria mesmo sem mudança")
    bsc = bss.add_parser("conferir", help="confere o pacote de dados e lista o que mudou no servidor")
    bsc.add_argument("--origem", help="instalação do servidor (padrão: caminhos.elements_oficial)")
    bs_.set_defaults(f=cmd_base)
    pb = sub.add_parser("publicar")
    pb.add_argument("versao", help="ex.: v0.1.1")
    pb.add_argument("--descricao")
    pb.add_argument("--sim", action="store_true", help="não pedir confirmação")
    pb.add_argument("--logo-cla", action="store_true", help="embute o logo do clã (tema.json -> logo_cla) na versão")
    pb.set_defaults(f=cmd_publicar)
    sp_ = sub.add_parser("skins-publicas",
                         help="acrescenta o elements.data público (skins_armas_public.json) a uma versão já publicada")
    sp_.add_argument("versao", help="ex.: v1.0.0")
    sp_.set_defaults(f=cmd_skins_publicas)
    args = ap.parse_args()
    if args.cmd == "gerar" and not args.todos and not args.slots:
        ap.error("informe slot(s) ou --todos")
    args.f(args)


if __name__ == "__main__":
    main()
