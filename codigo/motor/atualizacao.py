"""Atualização do próprio programa: manifesto assinado e partes da release.

Quem baixa e troca os arquivos é o Configurador (C#). Este módulo não acessa a rede: gera os pacotes na montagem,
confere o manifesto baixado e prepara a árvore nova numa pasta à parte, sempre com o código da versão instalada.

Release (github.com/interface-yakuza/interface-yakuza/releases/download/v<versão>/<nome>):
    atualizacao.json   manifesto: formato, versao, minima, arquivos {caminho: {tamanho, sha256, parte}},
                       partes {nome: {tamanho, sha256}}
    atualizacao.sig    assinatura Ed25519 (64 bytes) dos bytes exatos do atualizacao.json, com a chave das atualizações
    parte-<grupo>.zip  arquivos do programa, sem compressão, com os caminhos do manifesto

Site (interface-yakuza.github.io):
    instalador.json    arquivo de versão: formato, versao, data, novidades e, se preciso, atualizacao_automatica (false)
                       e extensoes_revogadas
    instalador.sig     assinatura Ed25519 de PREFIXO_AVISO + bytes exatos do instalador.json, com a chave das
                       atualizações. Sem ela válida, o Configurador não mostra aviso, novidades nem revogações; só o campo
                       que desliga a atualização automática vale sem assinatura (ele só desliga).

Só as árvores do programa entram (PROGRAMA). A pasta do programa também guarda o estado do jogador (jogos\\,
extensoes\\, configurador.json): nada fora de PROGRAMA é lido, trocado ou removido.
"""
import hashlib
import json
import os
import re
import shutil
import zipfile

from _base import ErroMotor, nome_reservado
import ed25519 as ED

FORMATO = 1
MANIFESTO, ASSINATURA = "atualizacao.json", "atualizacao.sig"
AVISO, ASSINATURA_AVISO = "instalador.json", "instalador.sig"
PREFIXO_AVISO = b"yakuza-aviso-v1\n"  # separa a assinatura do aviso da do manifesto (o mesmo de codigo/publicacao/assinar.py)
AQUI = os.path.dirname(os.path.abspath(__file__))
CHAVE_PUBLICA = os.path.join(AQUI, "chave_atualizacoes.pub")

# árvores do programa: arquivos da raiz (nomes exatos) e pastas inteiras
RAIZ_PROGRAMA = ("ConfiguradorYakuza.exe", "ConfiguradorYakuza.exe.config")
PASTAS_PROGRAMA = ("motor", "python", "conteudo", "previa")
IGNORAR = ("__pycache__",)
TEXTURAS = "conteudo/tema/surfaces.pck.dados"  # o arquivo grande (~169 MB): parte só dele

LIMITE_MANIFESTO = 2 * 2**20
LIMITE_ARQUIVOS = 20000
LIMITE_PARTES = 128
LIMITE_TOTAL = 2 * 2**30
LIMITE_AVISO = 64 * 1024  # os mesmos limites do Configurador
LIMITE_NOVIDADES, LIMITE_LINHA, LIMITE_REVOGADAS, LIMITE_PROFUNDIDADE = 5, 120, 64, 4
RE_VERSAO = re.compile(r"^v(\d{1,3})\.(\d{1,3})\.(\d{1,3})(-beta(\d{0,3}))?\Z")
RE_PARTE = re.compile(r"^parte-[a-z0-9][a-z0-9._-]{0,80}\.zip\Z")
RE_SHA = re.compile(r"^[0-9a-f]{64}\Z")
DATA_ZIP = (2026, 1, 1, 0, 0, 0)  # zips iguais para o mesmo conteúdo


def recusar(msg):
    raise ErroMotor("atualizacao_recusada", msg)


def nao_confere(msg):
    """O que foi baixado não confere com a assinatura ou com o manifesto assinado: a tela não manda baixar de fora."""
    raise ErroMotor("conferencia", msg)


def versao_partes(v):
    m = RE_VERSAO.match(v or "")
    if not m:
        return None
    beta = m.group(4) is not None
    n_beta = (int(m.group(5)) if m.group(5) else 1) if beta else 0
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0 if beta else 1, n_beta)


def maior(a, b):
    x, y = versao_partes(a), versao_partes(b)
    return x is not None and y is not None and x > y


def ler_chave_publica(caminho=CHAVE_PUBLICA):
    with open(caminho, encoding="ascii") as f:
        return bytes.fromhex(f.read().split()[0])


def caminho_seguro(rel):
    """Caminho relativo com '/', dentro de PROGRAMA, sem '..' nem unidade. None se inseguro."""
    if not isinstance(rel, str) or not rel or len(rel) > 240 or "\\" in rel or ":" in rel or rel.startswith("/"):
        return None
    if any(c in rel for c in '<>"|?*\0') or any(ord(c) < 32 for c in rel):
        return None
    partes = rel.split("/")
    if any(p in ("", ".", "..") or p != p.strip() or p.endswith(".") or nome_reservado(p) for p in partes):
        return None
    if len(partes) == 1:
        return rel if rel in RAIZ_PROGRAMA else None
    return rel if partes[0] in PASTAS_PROGRAMA and not any(p in IGNORAR for p in partes) else None


def sha_arquivo(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def arquivos_do_programa(raiz):
    """{caminho relativo com '/': caminho no disco} das árvores do programa em raiz."""
    r = {}
    for n in RAIZ_PROGRAMA:
        p = os.path.join(raiz, n)
        if os.path.isfile(p):
            r[n] = p
    for d in PASTAS_PROGRAMA:
        base = os.path.join(raiz, d)
        for pasta, subs, fs in os.walk(base):
            subs[:] = sorted(s for s in subs if s not in IGNORAR)
            for n in sorted(fs):
                p = os.path.join(pasta, n)
                rel = os.path.relpath(p, raiz).replace(os.sep, "/")
                if caminho_seguro(rel):
                    r[rel] = p
    return r


# ------------------------------------------------------------------ montagem

def grupo_de(rel, tamanho=0):
    """Uma das 4 partes (decisão de 01/12/2026): programa (Configurador e motor, muda a cada correção), python (quase
    nunca muda), texturas (o arquivo grande do tema) e conteúdo (o resto do conteúdo e as prévias)."""
    raiz = rel.split("/")[0]
    if "/" not in rel or raiz == "motor":
        return "parte-programa.zip"
    if raiz == "python":
        return "parte-python.zip"
    if rel == TEXTURAS:
        return "parte-texturas.zip"
    return "parte-conteudo.zip"


def gerar(pacote, versao, minima, assinar, destino):
    """Gera em destino o manifesto, a assinatura e as partes a partir da árvore do programa em pacote. Devolve o
    manifesto (dict). assinar(bytes) -> 64 bytes; na montagem, o processo isolado de codigo/publicacao/assinar.py (a chave
    nunca entra aqui); nos testes, pode ser a semente de teste (bytes)."""
    if versao_partes(versao) is None or versao_partes(minima) is None:
        raise ValueError(f"versão inválida: {versao} / {minima}")
    arqs = arquivos_do_programa(pacote)
    if "ConfiguradorYakuza.exe" not in arqs or not any(r.startswith("motor/") for r in arqs):
        raise ValueError(f"{pacote} não parece a pasta do programa (falta o Configurador ou o motor)")
    os.makedirs(destino, exist_ok=True)
    por_parte, arquivos = {}, {}
    for rel, p in arqs.items():
        t = os.path.getsize(p)
        parte = grupo_de(rel, t)
        por_parte.setdefault(parte, []).append(rel)
        arquivos[rel] = {"tamanho": t, "sha256": sha_arquivo(p), "parte": parte}
    partes = {}
    for parte, rels in sorted(por_parte.items()):
        alvo = os.path.join(destino, parte)
        with zipfile.ZipFile(alvo, "w", zipfile.ZIP_STORED) as z:
            for rel in sorted(rels):
                info = zipfile.ZipInfo(rel, DATA_ZIP)
                info.external_attr = 0o644 << 16
                with open(arqs[rel], "rb") as f, z.open(info, "w", force_zip64=True) as w:
                    while b := f.read(1 << 20):
                        w.write(b)
        partes[parte] = {"tamanho": os.path.getsize(alvo), "sha256": sha_arquivo(alvo)}
    manifesto = {"formato": FORMATO, "versao": versao, "minima": minima, "arquivos": arquivos, "partes": partes}
    bruto = json.dumps(manifesto, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    validar(bruto)
    with open(os.path.join(destino, MANIFESTO), "wb") as f:
        f.write(bruto)
    with open(os.path.join(destino, ASSINATURA), "wb") as f:
        f.write(assinar(bruto) if callable(assinar) else ED.assinar(assinar, bruto))
    return manifesto


# ------------------------------------------------------------------ conferência

def validar(bruto):
    """Manifesto (dict) se a forma estiver certa; recusa o resto. Não confere a assinatura."""
    if len(bruto) > LIMITE_MANIFESTO:
        recusar("manifesto grande demais")
    try:
        m = json.loads(bruto.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        recusar("manifesto ilegível")
    if not isinstance(m, dict) or m.get("formato") != FORMATO:
        recusar("formato do manifesto desconhecido")
    if versao_partes(m.get("versao")) is None or versao_partes(m.get("minima")) is None:
        recusar("versão do manifesto fora do formato")
    partes, arquivos = m.get("partes"), m.get("arquivos")
    if not isinstance(partes, dict) or not isinstance(arquivos, dict) or not arquivos:
        recusar("manifesto sem arquivos ou partes")
    if len(partes) > LIMITE_PARTES or len(arquivos) > LIMITE_ARQUIVOS:
        recusar("manifesto com arquivos ou partes demais")
    total = 0
    for nome, p in partes.items():
        if not RE_PARTE.match(nome) or not isinstance(p, dict) or type(p.get("tamanho")) is not int \
                or not 0 < p["tamanho"] <= LIMITE_TOTAL or not RE_SHA.match(str(p.get("sha256"))):
            recusar(f"parte inválida no manifesto: {nome!r}")
        total += p["tamanho"]
    if total > LIMITE_TOTAL:
        recusar("partes grandes demais")
    for rel, a in arquivos.items():
        if caminho_seguro(rel) is None:
            recusar(f"caminho fora do programa no manifesto: {rel!r}")
        if not isinstance(a, dict) or type(a.get("tamanho")) is not int or a["tamanho"] < 0 \
                or not RE_SHA.match(str(a.get("sha256"))) or a.get("parte") not in partes:
            recusar(f"arquivo inválido no manifesto: {rel!r}")
    if "ConfiguradorYakuza.exe" not in arquivos:
        recusar("manifesto sem o Configurador")
    if len({rel.lower() for rel in arquivos}) != len(arquivos):
        recusar("manifesto com dois caminhos que só diferem nas maiúsculas")
    return m


def conferir(bruto, assinatura, versao_instalada, versao_anunciada, raiz, chave=None):
    """Confere manifesto e assinatura e compara com o que está instalado em raiz.

    Devolve {versao, partes: [nomes a baixar], bytes, trocar: [caminhos], remover: [caminhos], exe: bool}."""
    chave = chave if chave is not None else ler_chave_publica()
    if len(assinatura) != 64 or not ED.verificar(chave, bruto, assinatura):
        nao_confere("assinatura do manifesto inválida (alterado ou de outra origem)")
    m = validar(bruto)
    if m["versao"] != versao_anunciada:
        recusar(f"o manifesto é da {m['versao']}, mas o site anuncia a {versao_anunciada}")
    if not maior(m["versao"], versao_instalada):
        recusar(f"o manifesto ({m['versao']}) não é mais novo que o programa ({versao_instalada})")
    if versao_partes(versao_instalada) < versao_partes(m["minima"]):
        recusar(f"a {m['versao']} não atualiza a partir da {versao_instalada}; baixe o instalador")
    instalados = arquivos_do_programa(raiz)
    # o Windows não diferencia maiúsculas: um arquivo que só mudou de caixa é troca, nunca troca + remoção
    por_caixa = {rel.lower(): p for rel, p in instalados.items()}
    novos = {rel.lower() for rel in m["arquivos"]}
    def diferente(rel, a):
        p = por_caixa.get(rel.lower())
        return p is None or os.path.basename(p) != rel.split("/")[-1] or os.path.getsize(p) != a["tamanho"] \
            or sha_arquivo(p) != a["sha256"]
    trocar = sorted(rel for rel, a in m["arquivos"].items() if diferente(rel, a))
    remover = sorted(rel for rel in instalados if rel.lower() not in novos)
    partes = sorted({m["arquivos"][rel]["parte"] for rel in trocar})
    return {"versao": m["versao"], "partes": partes, "bytes": sum(m["partes"][p]["tamanho"] for p in partes),
            "trocar": trocar, "remover": remover, "exe": "ConfiguradorYakuza.exe" in trocar}


def preparar(bruto, assinatura, versao_instalada, versao_anunciada, raiz, pasta_partes, preparo, chave=None):
    """Confere tudo de novo, confere as partes baixadas e monta em preparo os arquivos a trocar.

    Grava preparo\\plano.json ({versao, trocar, remover, exe}) e devolve o mesmo dict. Nada fora de preparo muda."""
    r = conferir(bruto, assinatura, versao_instalada, versao_anunciada, raiz, chave)
    m = validar(bruto)
    os.makedirs(preparo, exist_ok=True)
    precisa = sum(m["arquivos"][rel]["tamanho"] for rel in r["trocar"]) + 64 * 2**20  # folga para a troca
    livre = shutil.disk_usage(preparo).free
    if livre < precisa:
        raise ErroMotor("sem_espaco", f"Falta espaço para atualizar: são precisos {precisa / 2**20:.0f} MB e há "
                                      f"{livre / 2**20:.0f} MB livres. Libere espaço e abra o Configurador de novo.")
    por_parte = {}
    for rel in r["trocar"]:
        por_parte.setdefault(m["arquivos"][rel]["parte"], []).append(rel)
    for parte, rels in sorted(por_parte.items()):
        zp = os.path.join(pasta_partes, parte)
        esp = m["partes"][parte]
        if not os.path.isfile(zp):  # download que não terminou: falha comum, a tela oferece a página
            recusar(f"a parte {parte} não foi baixada")
        if os.path.getsize(zp) != esp["tamanho"] or sha_arquivo(zp) != esp["sha256"]:
            nao_confere(f"a parte {parte} baixada não confere com o manifesto")
        try:
            with zipfile.ZipFile(zp) as z:
                nomes = z.namelist()
                deveriam = sorted(x for x, a in m["arquivos"].items() if a["parte"] == parte)
                if sorted(nomes) != deveriam:
                    nao_confere(f"a parte {parte} não traz exatamente os arquivos do manifesto")
                for rel in rels:
                    a = m["arquivos"][rel]
                    destino = os.path.join(preparo, *rel.split("/"))
                    os.makedirs(os.path.dirname(destino), exist_ok=True)
                    h = hashlib.sha256()
                    n = 0
                    with z.open(rel) as src, open(destino, "wb") as dst:
                        while b := src.read(1 << 20):
                            n += len(b)
                            if n > a["tamanho"]:
                                break
                            h.update(b)
                            dst.write(b)
                    if n != a["tamanho"] or h.hexdigest() != a["sha256"]:
                        nao_confere(f"o arquivo {rel} da parte {parte} não confere com o manifesto")
        except zipfile.BadZipFile as ex:
            nao_confere(f"a parte {parte} está ilegível ({ex})")
        except OSError as ex:  # disco ou permissão ao gravar o preparo: não é a parte que está errada
            recusar(f"não deu para preparar a parte {parte} ({ex})")
    plano = {"versao": r["versao"], "trocar": r["trocar"], "remover": r["remover"], "exe": r["exe"]}
    with open(os.path.join(preparo, "plano.json"), "w", encoding="utf-8") as f:
        json.dump(plano, f, ensure_ascii=False)
    return plano


def ler_bytes(p, limite):
    with open(p, "rb") as f:
        d = f.read(limite + 1)
    if len(d) > limite:
        recusar(f"{os.path.basename(p)} grande demais")
    return d


# ------------------------------------------------------------------ aviso de versão (instalador.json do site)

def conferir_aviso(bruto, assinatura, versao_instalada, chave=None):
    """Campos do arquivo de versão, só se a assinatura conferir (PREFIXO_AVISO + bytes, chave das atualizações).

    Devolve {versao (só se for maior que a instalada, senão None), novidades (limpas e cortadas), revogadas (no
    formato), automatica (False só se o arquivo desliga)}. Assinatura ausente ou inválida: ErroMotor("aviso_invalido")."""
    chave = chave if chave is not None else ler_chave_publica()
    if len(bruto) > LIMITE_AVISO:
        raise ErroMotor("aviso_invalido", "arquivo de versão grande demais")
    if len(assinatura) != 64 or not ED.verificar(chave, PREFIXO_AVISO + bruto, assinatura):
        raise ErroMotor("aviso_invalido", "arquivo de versão sem assinatura válida")
    try:
        texto = bruto.decode("utf-8").lstrip("\ufeff")
        if _profundidade(texto) > LIMITE_PROFUNDIDADE:
            raise ValueError("aninhado demais")
        d = json.loads(texto)
    except (UnicodeDecodeError, ValueError):
        raise ErroMotor("aviso_invalido", "arquivo de versão ilegível")
    if not isinstance(d, dict) or type(d.get("formato")) is not int or d["formato"] != 1:
        raise ErroMotor("aviso_invalido", "formato do arquivo de versão desconhecido")
    rev = d.get("extensoes_revogadas")
    revogadas = [x for x in rev if isinstance(x, str) and RE_SHA.match(x)][:LIMITE_REVOGADAS] \
        if isinstance(rev, list) else []
    v = d.get("versao")
    nova = isinstance(v, str) and versao_partes(v) is not None and maior(v, versao_instalada)
    novidades = []
    if nova and isinstance(d.get("novidades"), list):
        for linha in [x for x in d["novidades"] if isinstance(x, str)][:LIMITE_NOVIDADES]:
            limpa = "".join(c for c in linha if not _controle(c)).strip()
            if len(limpa) > LIMITE_LINHA:
                limpa = limpa[:LIMITE_LINHA] + "…"
            if limpa:
                novidades.append(limpa)
    return {"versao": v if nova else None, "novidades": novidades, "revogadas": revogadas,
            "automatica": d.get("atualizacao_automatica") is not False}


def _profundidade(texto):
    """Maior aninhamento de listas e objetos do JSON (fora dos textos), o mesmo limite que o Configurador usava."""
    nivel = maximo = 0
    em_texto = escape = False
    for c in texto:
        if em_texto:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                em_texto = False
        elif c == '"':
            em_texto = True
        elif c in "[{":
            nivel += 1
            maximo = max(maximo, nivel)
        elif c in "]}":
            nivel -= 1
    return maximo


def _controle(c):
    import unicodedata
    return unicodedata.category(c) == "Cc"
