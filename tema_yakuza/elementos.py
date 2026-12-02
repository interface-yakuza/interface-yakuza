"""elements.data do tema Yakuza: base oficial guardada no tema + receita de skins (skins_armas.json).

    tema_yakuza\\elementos\\elements.data   cópia do elements.data oficial do servidor
    tema_yakuza\\elementos\\base.json       origem, data, tamanho, md5 e sha256 da cópia
    tema_yakuza\\elementos\\<pacote>.pck    cópia oficial do pacote de apoio das torres (apoio.json)
    saida\\elements.data / elements.json    montados pelo empacotar (base + receitas)
    saida\\<pacote>.pck, saida\\soltos\\     pacote de apoio e arquivos soltos, só com a receita das torres ativa

As regras da receita de skins ficam no skins_armas.py e as das torres no torres.py (fontes únicas).

Receitas extras: outro código pode registrar receitas que mudam campos do elements.data depois das torres
(registrar_extra). Sem receitas extras registradas, o elements.data e a assinatura são os de antes.
"""
import datetime
import hashlib
import json
import os
import sys
import shutil
import struct

import importlib.util
import skins_armas as SA
import torres as TR
from pck import PckError, abrir_leitura
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # yakuza-pw (projeto.py)
import projeto as PJ  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
PASTA = PJ.ELEMENTOS
BASE = os.path.join(PASTA, "elements.data")
BASE_JSON = os.path.join(PASTA, "base.json")
APOIO_JSON = os.path.join(PASTA, "apoio.json")
NOME = "elements.data"            # nome em saida\ e em distribuicao\vX.Y.Z\
DESTINO_JOGO = os.path.join("data", "elements.data")  # caminho relativo na pasta do jogo
INTERFACE_EXTENSAO = 1           # versão da interface das receitas extras
PASTA_SO_SKINS = "so_skins"      # saida\so_skins\elements.data: só as skins, sem o anel (o elements.data público)
PASTA_SOLTOS = "soltos"           # saida\soltos\<caminho no jogo> e <extras>\soltos\<caminho no jogo>
FORMATO = 1                       # muda a assinatura se a forma de montar mudar


class ErroElementos(Exception):
    pass


def hashes(path):
    """(tamanho, md5, sha256) lendo em blocos."""
    m, s = hashlib.md5(), hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            m.update(b)
            s.update(b)
    return os.path.getsize(path), m.hexdigest(), s.hexdigest()


def validar(path):
    """Confere se o arquivo é um elements.data suportado. ErroElementos se não for."""
    if not os.path.isfile(path):
        raise ErroElementos(f"não encontrado: {path}")
    try:
        return SA.Elementos(path)
    except (ValueError, OSError) as ex:
        raise ErroElementos(f"{path}: elements.data não suportado ({ex})")


def _gravar_atomico(destino, dados):
    tmp = destino + ".novo"
    with open(tmp, "wb") as f:
        f.write(dados)
    if hashlib.sha256(open(tmp, "rb").read()).hexdigest() != hashlib.sha256(dados).hexdigest():
        os.remove(tmp)
        raise ErroElementos(f"cópia corrompida ao gravar {destino}")
    os.replace(tmp, destino)


# ================================================================ base oficial

def ler_base_json():
    if not os.path.isfile(BASE_JSON):
        return None
    with open(BASE_JSON, encoding="utf-8") as f:
        return json.load(f)


def conferir_base():
    """Confere a base guardada contra o base.json. Devolve o base.json."""
    meta = ler_base_json()
    if meta is None or not os.path.isfile(BASE):
        raise ErroElementos(f"base do elements.data não importada ({BASE}). "
                            "Rode: python tema_yakuza.py elementos importar")
    tam, _md5, sha = hashes(BASE)
    if tam != meta["tamanho"] or sha != meta["sha256"]:
        raise ErroElementos(f"{BASE} foi alterado (tamanho/sha256 não batem com o base.json). "
                            "Importe a base de novo.")
    return meta


def importar(pasta):
    """Copia <pasta>\\data\\elements.data para a base do tema (só lê a origem).

    Devolve (base.json, mudou: bool)."""
    src = os.path.join(pasta, DESTINO_JOGO)
    if not os.path.isfile(src):
        raise ErroElementos(f"não há {DESTINO_JOGO} em {pasta}")
    antes = (os.path.getsize(src), os.path.getmtime(src))
    dados = open(src, "rb").read()
    try:
        SA.Elementos(dados=dados)
    except ValueError as ex:
        raise ErroElementos(f"{src}: elements.data não suportado ({ex}). A base atual foi mantida.")
    sha = hashlib.sha256(dados).hexdigest()
    atual = ler_base_json()
    if atual and atual.get("sha256") == sha and os.path.isfile(BASE):
        return conferir_base(), False
    meta = {"origem": os.path.abspath(pasta), "arquivo": os.path.abspath(src),
            "importado_em": datetime.datetime.now().isoformat(timespec="seconds"),
            "data_arquivo": datetime.datetime.fromtimestamp(antes[1]).isoformat(timespec="seconds"),
            "tamanho": len(dados), "md5": hashlib.md5(dados).hexdigest(), "sha256": sha,
            "md5_anterior": atual.get("md5") if atual else None}
    os.makedirs(PASTA, exist_ok=True)
    _gravar_atomico(BASE, dados)
    _gravar_atomico(BASE_JSON, json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"))
    if (os.path.getsize(src), os.path.getmtime(src)) != antes:
        raise ErroElementos(f"a origem {src} mudou durante a importação")
    return meta, True


# ================================================================ base do pacote de apoio das torres

def ler_receita_torres(receita=None):
    """Receita das torres (dict) ou None se estiver inativa. ErroElementos se não puder ser lida."""
    try:
        r = TR.ler_receita(receita)
    except ValueError as ex:
        raise ErroElementos(str(ex))
    return r if TR.ativa(r) else None


def caminho_apoio(nome):
    return os.path.join(PASTA, nome)


def ler_apoio_json():
    if not os.path.isfile(APOIO_JSON):
        return None
    with open(APOIO_JSON, encoding="utf-8") as f:
        return json.load(f)


def conferir_apoio(nome):
    """Confere a cópia oficial do pacote de apoio contra o apoio.json. Devolve o apoio.json."""
    meta = ler_apoio_json()
    p = caminho_apoio(nome)
    if meta is None or meta.get("nome") != nome or not os.path.isfile(p):
        raise ErroElementos(f"base do pacote de apoio {nome} não importada ({p}). "
                            "Rode: python tema_yakuza.py elementos importar")
    tam, _md5, sha = hashes(p)
    if tam != meta["tamanho"] or sha != meta["sha256"]:
        raise ErroElementos(f"{p} foi alterado (tamanho/sha256 não batem com o apoio.json). Importe de novo.")
    return meta


def importar_apoio(pasta, nome):
    """Copia <pasta>\\<nome> para a base do pacote de apoio (só lê a origem). Devolve (apoio.json, mudou)."""
    src = os.path.join(pasta, nome)
    if not os.path.isfile(src):
        raise ErroElementos(f"não há {nome} em {pasta} (pacote de apoio das torres)")
    antes = (os.path.getsize(src), os.path.getmtime(src))
    tam, md5, sha = hashes(src)
    atual = ler_apoio_json()
    if atual and atual.get("nome") == nome and atual.get("sha256") == sha and os.path.isfile(caminho_apoio(nome)):
        return conferir_apoio(nome), False
    try:
        abrir_leitura(src).close()
    except (PckError, OSError, struct.error) as ex:
        raise ErroElementos(f"{src} não é um .pck válido ({ex}). A base atual foi mantida.")
    os.makedirs(PASTA, exist_ok=True)
    tmp = caminho_apoio(nome) + ".novo"
    shutil.copyfile(src, tmp)
    if hashes(tmp)[2] != sha:
        os.remove(tmp)
        raise ErroElementos(f"cópia corrompida ao importar {src}")
    os.replace(tmp, caminho_apoio(nome))
    meta = {"nome": nome, "origem": os.path.abspath(pasta), "arquivo": os.path.abspath(src),
            "importado_em": datetime.datetime.now().isoformat(timespec="seconds"),
            "data_arquivo": datetime.datetime.fromtimestamp(antes[1]).isoformat(timespec="seconds"),
            "tamanho": tam, "md5": md5, "sha256": sha, "sha256_anterior": atual.get("sha256") if atual else None}
    _gravar_atomico(APOIO_JSON, json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"))
    if (os.path.getsize(src), os.path.getmtime(src)) != antes:
        raise ErroElementos(f"a origem {src} mudou durante a importação")
    return meta, True


# ================================================================ montagem

def assinatura(base_md5, skins, torres=None, extras=None):
    """Identifica o elements.data da interface: base oficial + entradas ativas da receita de skins (normalizadas)
    + o resumo das torres e os das receitas extras ({chave: resumo}), cada um só com a sua receita ativa (sem elas,
    a assinatura é a de antes)."""
    chave = {"formato": FORMATO, "base_md5": base_md5, "skins": SA.entradas_normalizadas(skins)}
    if torres is not None:
        chave["torres"] = torres
    for k, v in (extras or {}).items():
        if k in chave:
            raise ErroElementos(f"receita extra com chave reservada: {k}")
        chave[k] = v
    return hashlib.sha256(json.dumps(chave, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


# ================================================================ receitas extras

_EXTRAS = []


def registrar_extra(receita, requer_interface):
    """Registra uma receita extra. receita: chave (nome no elements.json e na assinatura), usa_apoio (as entradas vão
    no pacote de apoio das torres), planejar(dados, pasta_pcks) -> (plano, resumo) ou (None, None) se inativa, e
    descrever(resumo) -> texto. plano: aplicar(bytearray), conferir(bytes), faixas(), entradas_apoio, texto()."""
    if requer_interface != INTERFACE_EXTENSAO:
        raise ErroElementos(f"a receita extra '{getattr(receita, 'chave', '?')}' requer a interface {requer_interface}; "
                            f"este tema tem a {INTERFACE_EXTENSAO}")
    if any(r.chave == receita.chave for r in _EXTRAS):
        raise ErroElementos(f"receita extra registrada duas vezes: {receita.chave}")
    _EXTRAS.append(receita)


def extras_registrados():
    return list(_EXTRAS)


def limpar_extras():
    del _EXTRAS[:]


def carregar_extras(caminhos):
    """Importa cada arquivo .py e chama registrar(elementos). ErroElementos se faltar."""
    import sys
    for c in caminhos or []:
        if not os.path.isfile(c):
            raise ErroElementos(f"receita extra não encontrada: {c} (local.json -> extras_tema)")
        nome = "extra_" + hashlib.sha1(os.path.abspath(c).lower().encode()).hexdigest()[:12]
        spec = importlib.util.spec_from_file_location(nome, c)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[nome] = mod
        spec.loader.exec_module(mod)
        mod.registrar(sys.modules[__name__])


def planejar_extras(dados, pasta_pcks, extras=None):
    """[(receita, plano, resumo)] das receitas extras ativas."""
    r = []
    for x in (_EXTRAS if extras is None else extras):
        plano, resumo = x.planejar(dados, pasta_pcks)
        if plano is not None:
            r.append((x, plano, resumo))
    return r


def planejar_torres(dados, pasta_pcks, receita_torres=None):
    """(plano, resumo) das torres, ou (None, None) com a receita inativa. ErroElementos se algo falhar."""
    r = ler_receita_torres(receita_torres)
    if r is None:
        return None, None
    try:
        plano = TR.planejar(dados, pasta_pcks, r)
    except TR.ReceitaTorresInvalida as ex:
        raise ErroElementos("a receita torres_alcance.json tem problemas; o elements.data não foi montado:\n"
                            + "\n".join(ex.erros))
    apoio = conferir_apoio(plano.rec.pacote)
    return plano, plano.resumo(apoio["sha256"])


def assinatura_atual(receita=None, receita_torres=None, pasta_pcks=None, extras=None):
    meta = conferir_base()
    try:
        skins = SA.ler_receita(receita)
    except ValueError as ex:
        raise ErroElementos(str(ex))
    torres = None
    extras = _EXTRAS if extras is None else extras
    com_torres = ler_receita_torres(receita_torres) is not None
    if (com_torres or extras) and pasta_pcks is None:
        raise ErroElementos("a assinatura com a receita das torres ou receitas extras precisa da pasta dos pacotes")
    if com_torres:
        _plano, torres = planejar_torres(open(BASE, "rb").read(), pasta_pcks, receita_torres)
    ex = {x.chave: r for x, _p, r in planejar_extras(open(BASE, "rb").read(), pasta_pcks, extras)} if extras else {}
    return assinatura(meta["md5"], skins, torres, ex)


def arquivos_extras(info):
    """{nome no tema: {tamanho, sha256}} do pacote de apoio e dos soltos de um elements.json (vazio sem torres)."""
    t = (info or {}).get("torres")
    if not t:
        return {}
    out = {t["pacote_apoio"]["nome"]: {k: t["pacote_apoio"][k] for k in ("tamanho", "sha256")}}
    for rel, d in t["soltos"].items():
        out[os.path.join(PASTA_SOLTOS, rel)] = dict(d)
    return out


def destino_no_jogo(nome):
    """Caminho relativo na pasta do jogo de um arquivo do tema (elements.data, pacote, solto)."""
    if nome == NOME:
        return DESTINO_JOGO
    prefixo = PASTA_SOLTOS + os.sep
    return nome[len(prefixo):] if nome.startswith(prefixo) else nome


def conferir_bytes(final, base, faixas):
    """Fora das faixas [(ini, fim)], final tem de ser igual à base, com o mesmo tamanho."""
    if len(final) != len(base):
        raise ErroElementos("verificação falhou: o tamanho do elements.data mudou")
    fim = 0
    for ini, f in sorted(faixas):
        if ini < fim:
            ini = fim
        if final[fim:ini] != base[fim:ini]:
            raise ErroElementos(f"verificação falhou: bytes alterados fora das trocas (perto de {fim:#x})")
        fim = max(fim, f)
    if final[fim:] != base[fim:]:
        raise ErroElementos("verificação falhou: bytes alterados fora das trocas (no fim do arquivo)")


def pasta_pacotes(caminhos):
    """Pasta com os .pck originais (models/configs) para conferir os modelos da receita."""
    for chave in ("elements_oficial", "origem_servidor"):
        p = caminhos.get(chave)
        if p and os.path.isfile(os.path.join(p, "models.pck")) and os.path.isfile(os.path.join(p, "configs.pck")):
            return p
    raise ErroElementos("nenhuma pasta com models.pck/configs.pck em caminhos.elements_oficial/origem_servidor")


def montar(saida_dir, pasta_pcks, receita=None, mostrar=print, receita_torres=None, com_torres=True,
           extras=None):
    """Grava <saida_dir>\\elements.data (base + skins + torres + receitas extras) e elements.json; com a receita das
    torres ativa, também o pacote de apoio (com as entradas das receitas extras) e saida\\soltos\\. Devolve o
    elements.json. extras=None usa as receitas extras registradas.

    Se alguma receita tiver erro, nada em saida é substituído.

    com_torres=False monta só as skins (o elements.data público): sem o anel e sem as receitas extras, sem pacote
    de apoio nem soltos (e sem apagar os soltos de saida_dir), com a assinatura sem as torres e sem as extras.

    Uma receita extra que usa o pacote de apoio, ativa com a receita das torres inativa, faz a montagem abortar."""
    meta = conferir_base()
    try:
        skins = SA.ler_receita(receita)
    except ValueError as ex:
        raise ErroElementos(str(ex))
    base = open(BASE, "rb").read()
    el = SA.Elementos(dados=base)
    pacotes = SA.Pacotes(pasta_pcks)
    try:
        planos = SA.aplicar_receita(el, pacotes, skins)
    except SA.ReceitaInvalida as ex:
        raise ErroElementos("a receita skins_armas.json tem problemas; o elements.data não foi montado:\n"
                            + "\n".join(ex.erros))
    finally:
        pacotes.fechar()
    # torres depois das skins: só o file_model dos registros das torres muda
    plano, resumo = planejar_torres(bytes(el.d), pasta_pcks, receita_torres) if com_torres else (None, None)
    # receitas extras depois das torres
    ext = planejar_extras(bytes(el.d), pasta_pcks, extras) if com_torres else []
    for x, _p, _r in ext:
        if x.usa_apoio and not plano:
            raise ErroElementos(f"a receita extra '{x.chave}' está ativa, mas a torres_alcance.json não: ela usa o "
                                "pacote de apoio das torres. Ative as torres ou desative a receita extra.")
    if plano:
        TR.aplicar(el.d, plano)
    for _x, p, _r in ext:
        p.aplicar(el.d)
    final = bytes(el.d)
    try:
        SA.conferir_resultado(final, planos)
        if plano:
            TR.conferir_trocas(final, plano)
        for _x, p, _r in ext:
            p.conferir(final)
    except ValueError as ex:
        raise ErroElementos(str(ex))
    faixas = ([(a.off, a.off + SA.TAM_ARMA) for a, _o, _m in planos] + (plano.faixas() if plano else [])
              + [f for _x, p, _r in ext for f in p.faixas()])
    conferir_bytes(final, base, faixas)
    if mostrar:
        SA.descrever_planos(el, planos, mostrar)
        if plano:
            mostrar(f"\nTorres (anel de alcance): {len(plano.trocas)} torres, {len(plano.ecms)} .ecm, "
                    f"{len(plano.soltos)} arquivos soltos, pacote de apoio {plano.rec.pacote}")
        for _x, p, _r in ext:
            mostrar(p.texto())
    info = {
        "formato": FORMATO,
        "assinatura": assinatura(meta["md5"], skins, resumo, {x.chave: r for x, _p, r in ext}),
        "base": {k: meta[k] for k in ("md5", "sha256", "tamanho", "origem", "importado_em")},
        "skins": [{"alvo": a.id, "nome": a.nome, "origem": o.id if o else None, "origem_nome": o.nome if o else None,
                   # subtipo final, relido do resultado (o objeto 'a' guarda o valor de antes da troca)
                   "subtipo": el.subtipos[struct.unpack_from("<I", final, a.off + SA.A_SUB)[0]]}
                  for a, o, _ in planos],
        "tamanho": len(final),
        "sha256": hashlib.sha256(final).hexdigest(),
    }
    os.makedirs(saida_dir, exist_ok=True)
    nome_apoio = plano.rec.pacote if plano else None
    soltos_dir = os.path.join(saida_dir, PASTA_SOLTOS)
    if plano:
        # pacote de apoio e soltos primeiro (em .novo); o elements.data só é trocado no fim
        destino = os.path.join(saida_dir, nome_apoio)
        try:
            apoio_extra = {}
            for x, p, _r in ext:
                if x.usa_apoio:
                    for n, d in p.entradas_apoio.items():
                        if n in apoio_extra:
                            raise ValueError(f"pacote de apoio: entrada repetida entre receitas extras: {n}")
                        apoio_extra[n] = d
            TR.gravar_pacote_apoio(destino + ".novo", caminho_apoio(nome_apoio), plano, apoio_extra or None)
        except ValueError as ex:
            raise ErroElementos(str(ex))
        tmp_soltos = soltos_dir + ".novo"
        if os.path.exists(tmp_soltos):
            shutil.rmtree(tmp_soltos)
        for rel, dados in plano.soltos.items():
            p = os.path.join(tmp_soltos, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(dados)
        tam, _md5, sha = hashes(destino + ".novo")
        info["torres"] = {
            **resumo,
            "variante": plano.rec.variante_nome,  # fora da assinatura: com "linha", ela fica a da v1.0.0
            "pacote_apoio": {"nome": nome_apoio, "tamanho": tam, "sha256": sha},
            "soltos": {rel: {"tamanho": len(d), "sha256": TR.sha256(d)} for rel, d in sorted(plano.soltos.items())},
        }
        for x, _p, r in ext:
            info[x.chave] = r   # as entradas das receitas extras estão no pacote de apoio registrado em info["torres"]
        os.replace(destino + ".novo", destino)
        if os.path.exists(soltos_dir):
            shutil.rmtree(soltos_dir)
        os.replace(tmp_soltos, soltos_dir)
    elif com_torres and os.path.exists(soltos_dir):
        shutil.rmtree(soltos_dir)  # sobra de uma montagem com a receita ativa
    _gravar_atomico(os.path.join(saida_dir, NOME), final)
    _gravar_atomico(os.path.join(saida_dir, "elements.json"),
                    json.dumps(info, ensure_ascii=False, indent=2).encode("utf-8"))
    return info


def ler_info_saida(saida_dir):
    """elements.json de saida conferido contra o elements.data. ErroElementos se faltar ou não bater."""
    dados, js = os.path.join(saida_dir, NOME), os.path.join(saida_dir, "elements.json")
    if not os.path.isfile(dados) or not os.path.isfile(js):
        raise ErroElementos(f"falta {dados} ou elements.json. Rode 'empacotar' antes.")
    with open(js, encoding="utf-8") as f:
        info = json.load(f)
    tam, _md5, sha = hashes(dados)
    if tam != info.get("tamanho") or sha != info.get("sha256"):
        raise ErroElementos("saida\\elements.data não confere com saida\\elements.json. Rode 'empacotar' de novo.")
    for nome, d in arquivos_extras(info).items():
        p = os.path.join(saida_dir, nome)
        if not os.path.isfile(p) or hashes(p)[0] != d["tamanho"] or hashes(p)[2] != d["sha256"]:
            raise ErroElementos(f"saida\\{nome} falta ou não confere com saida\\elements.json. "
                                "Rode 'empacotar' de novo.")
    return info
