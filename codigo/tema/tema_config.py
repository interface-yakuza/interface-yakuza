"""Configuração do tema (tema.json, slots), pastas das versões e da base, e utilidades comuns."""
import datetime
import hashlib
import io
import json
import os
import re
import sys
from pck import Pck, PckError, gravar_com_trocas, gravar_novo
import elementos as EL
import projeto as PJ
import numpy as np
from PIL import Image

APROVADA = os.path.join(PJ.ARTE, "aprovada")
SAIDA = PJ.SAIDA_TEMA
ENV_KEYS = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}


def carregar_json(nome):
    with open(os.path.join(PJ.RECEITAS, nome), encoding="utf-8") as f:
        return json.load(f)


TEMA = carregar_json("tema.json")
# local\\local.json (opcional, fora do git): caminhos deste PC e receitas extras (extras_tema: [arquivo.py, ...])
LOCAL = PJ.LOCAL
TEMA["caminhos"].update(LOCAL.get("caminhos") or {})


def _absoluto(c):
    """Caminho do tema.json/local.json: relativo à raiz do repositório, ou absoluto (instalações do jogo)."""
    return os.path.normpath(os.path.join(PJ.RAIZ, c)) if isinstance(c, str) and c else c


TEMA["caminhos"] = {k: _absoluto(v) for k, v in TEMA["caminhos"].items()}
# pastas do projeto (projeto.py), a menos que o local.json do tema diga outra coisa
for _k, _v in (("distribuicao", PJ.DIST_PUBLICA), ("distribuicao_extras", PJ.DIST_EXTRAS), ("material", PJ.MATERIAL),
               ("referencia", os.path.join(PJ.REFERENCIA_ESTILO, "referência.jpeg"))):
    TEMA["caminhos"].setdefault(_k, _v)
for _sec, _k in (("materiais", "referencia"), ("bosses", "referencia_world")):
    if TEMA.get("mapas", {}).get(_sec, {}).get(_k):
        TEMA["mapas"][_sec][_k] = _absoluto(TEMA["mapas"][_sec][_k])
# material de trabalho (variantes geradas, pranchas): fora do repositório, em caminhos.material
MATERIAL = TEMA["caminhos"].get("material") or PJ.MATERIAL
GERADA = os.path.join(MATERIAL, "arte", "gerada")
PRANCHAS = os.path.join(MATERIAL, "pranchas")
SLOTS = carregar_json("slots.json")["slots"]  # o que o pacote do tema usa
# slots de opção do instalador (estilos dos painéis, imagem do grupo): geram, aprovam e entram em prancha pelo id,
# mas nunca no pacote padrão do tema (não estão em SLOTS)
SLOTS_VISUAL = carregar_json("slots_visual.json")["slots"] if os.path.isfile(os.path.join(PJ.RECEITAS, "slots_visual.json")) else []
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
        return PJ.RECEITAS  # o manifesto (efeitos.json); os arquivos ficam em entradas\\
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
                 "Se a pasta distribuicao ainda tem os .pck soltos, rode antes: python -m codigo.tema.tema_yakuza versionar")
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


def descrever_pacote(path):
    return {"tamanho": os.path.getsize(path), "sha256": sha256(path)}
