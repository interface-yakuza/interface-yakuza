"""Modo Avançado das skins: trocas escolhidas pelo jogador no próprio jogo dele.

Nada vem pronto da montagem: o catálogo, os ícones e as trocas saem do elements.data e do surfaces.pck do jogador.
As regras de compatibilidade são as do skins_armas.py (tipo de ação e grupos da 1.2.6).

Troca (na opção skins_avancadas): {"alvo": id, "origem": id, "animacao": bool, "icone": "manter"|"origem",
"chao": "origem"|"manter"}. Sem nomes: as opções vão ao motor pela linha de comando.
Arquivo .yakskins: {"formato": "yakuza-skins", "versao": 1, "skins": [troca + "nome_alvo" e "nome_origem"]}.
"""
import hashlib
import json
import ntpath
import os
import struct
import zlib

import _base  # noqa: F401
from _base import ErroMotor
import skins_armas as SA
from pck import PckError, abrir_leitura

MAX_TROCAS = 200
MAX_ARQUIVO = 1 << 20
FORMATO_ARQ = "yakuza-skins"
VERSAO_ARQ = 1
ICONES = "surfaces\\iconset\\iconlist_ivtrm"
COLUNAS = 64
VERSAO_CACHE = 1


# ---------------------------------------------------------------- forma das trocas

def _troca(t):
    """Troca na forma canônica, ou None se malformada."""
    if not isinstance(t, dict):
        return None
    alvo, origem = t.get("alvo"), t.get("origem")
    if type(alvo) is not int or type(origem) is not int or alvo <= 0 or origem <= 0:
        return None
    animacao = t.get("animacao", False)
    icone, chao = t.get("icone", "manter"), t.get("chao", "origem")
    if type(animacao) is not bool or icone not in ("manter", "origem") or chao not in ("origem", "manter"):
        return None
    return {"alvo": alvo, "origem": origem, "animacao": animacao, "icone": icone, "chao": chao}


def normalizar(v):
    """Lista de trocas: descarta as malformadas; alvo repetido vale a última; no máximo MAX_TROCAS."""
    if not isinstance(v, list):
        return None
    por_alvo = {}
    for t in v:
        c = _troca(t)
        if c is not None:
            por_alvo.pop(c["alvo"], None)
            por_alvo[c["alvo"]] = c
    return list(por_alvo.values())[:MAX_TROCAS]


# ---------------------------------------------------------------- conferência contra o jogo

def _visual_ok(el, item):
    return item is not None and not SA.e_teste(item.nome) and bool(SA.norm(item.dir) or SA.norm(item.esq))


def _alvo_ok(el, a):
    return a is not None and SA.tipo_visivel(el, a.maj, a.sub) and not SA.e_teste(a.nome) and a.maos != (False, False)


def conferir_troca(el, t):
    """(alvo, visual, receita do skins_armas) ou levanta ValueError com o motivo, para o jogador."""
    alvo = el.arma_por_id.get(t["alvo"])
    if alvo is None:
        moda = next((m for m in el.armas_moda if m.id == t["alvo"]), None)
        raise ValueError("arma de moda não pode ser alvo" if moda else f"a arma {t['alvo']} não existe no seu jogo")
    if not _alvo_ok(el, alvo):
        raise ValueError(f"{alvo.nome} é de um tipo de arma que não aparece na 1.2.6")
    visual = el.item(t["origem"])
    if not _visual_ok(el, visual):
        raise ValueError(f"o visual {t['origem']} não existe no seu jogo")
    if visual.id == alvo.id:
        raise ValueError("o visual é a própria arma")
    if SA.compatibilidade(el, alvo, visual, True) is None:
        raise ValueError(f"{visual.nome} é de outro grupo de arma")
    s = {"alvo": alvo.id, "origem": visual.id, "icone": t["icone"], "chao": t["chao"]}
    if t["animacao"]:
        sub = SA.subtipo_para_animacao(el, alvo, visual, True)
        if sub is not None:
            s["subtipo"] = sub
    return alvo, visual, s


def _campo(valor):
    b = valor.encode("gbk")
    if len(b) >= SA.CAMPO:
        raise ValueError(f"caminho longo demais: {valor}")
    return b + b"\0" * (SA.CAMPO - len(b))


def faixas(dados, trocas, pacotes, avisos):
    """[(posição, bytes)] das trocas válidas sobre o original. Troca inválida vira aviso e é pulada.
    ValueError (formato desconhecido) se o arquivo não for suportado."""
    el = SA.Elementos(dados=dados)
    r = []
    for t in trocas:
        try:
            alvo, _v, s = conferir_troca(el, t)
            _alvo, _org, mud = SA.planejar(el, pacotes, s)
            for _desc, off, tipo, _antigo, novo in mud:
                b = _campo(novo) if tipo == "str" else struct.pack("<I", novo)
                if bytes(dados[off:off + len(b)]) != b:
                    r.append((off, b))
        except (ValueError, UnicodeError) as ex:
            nome = el.arma_por_id[t["alvo"]].nome if t["alvo"] in el.arma_por_id else str(t["alvo"])
            avisos.append(f"A skin de {nome} foi ignorada: {ex}.")
    return r


# ---------------------------------------------------------------- catálogo e ícones

def _png(largura, altura, rgba):
    def bloco(tipo, dados):
        c = tipo + dados
        return struct.pack(">I", len(dados)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
    linha = largura * 4
    cru = b"".join(b"\0" + rgba[y * linha:(y + 1) * linha] for y in range(altura))
    return (b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 6, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(cru, 6)) + bloco(b"IEND", b""))


def _cor565(c):
    r, g, b = (c >> 11) & 31, (c >> 5) & 63, c & 31
    return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)


class Atlas:
    """Atlas de ícones do jogo (iconlist_ivtrm.txt + .dds), DXT1 ou A8R8G8B8. Decodifica só as células pedidas."""

    def __init__(self, txt, dds):
        linhas = txt.decode("gbk", "replace").splitlines()
        self.lw, self.lh, self.linhas, self.colunas = (int(x) for x in linhas[:4])
        self.indice = {}
        for i, n in enumerate(linhas[4:]):
            self.indice.setdefault(n.strip().lower(), i)
        if dds[:4] != b"DDS ":
            raise ValueError("atlas de ícones não é DDS")
        self.altura, self.largura = struct.unpack_from("<II", dds, 12)
        flags_pf, fourcc, bits = struct.unpack_from("<I4sI", dds, 80)
        self.formato = "dxt1" if fourcc == b"DXT1" else ("argb" if bits == 32 else None)
        if self.formato is None:
            raise ValueError("formato do atlas de ícones não suportado")
        self.dados = memoryview(dds)[128:]

    def celula(self, nome):
        return self.indice.get(ntpath.basename(nome or "").strip().lower())

    def rgba(self, i):
        """32×32 (ou o tamanho do atlas) em RGBA, linha a linha."""
        cx, cy = (i % self.colunas) * self.lw, (i // self.colunas) * self.lh
        out = bytearray(self.lw * self.lh * 4)
        if self.formato == "argb":
            for y in range(self.lh):
                o = ((cy + y) * self.largura + cx) * 4
                s = self.dados[o:o + self.lw * 4]
                for x in range(self.lw):
                    b, g, r, a = s[x * 4:x * 4 + 4]
                    out[(y * self.lw + x) * 4:(y * self.lw + x) * 4 + 4] = bytes((r, g, b, a))
            return bytes(out)
        bpl = self.largura // 4
        for by in range(self.lh // 4):
            for bx in range(self.lw // 4):
                o = (((cy // 4) + by) * bpl + (cx // 4) + bx) * 8
                c0, c1, idx = struct.unpack_from("<HHI", self.dados, o)
                p0, p1 = _cor565(c0), _cor565(c1)
                if c0 > c1:
                    pal = (p0 + (255,), p1 + (255,), tuple((2 * a + b) // 3 for a, b in zip(p0, p1)) + (255,),
                           tuple((a + 2 * b) // 3 for a, b in zip(p0, p1)) + (255,))
                else:
                    pal = (p0 + (255,), p1 + (255,), tuple((a + b) // 2 for a, b in zip(p0, p1)) + (255,), (0, 0, 0, 0))
                pal = [bytes(p) for p in pal]
                for py in range(4):
                    base = ((by * 4 + py) * self.lw + bx * 4) * 4
                    out[base:base + 16] = b"".join(pal[(idx >> (2 * (py * 4 + px))) & 3] for px in range(4))
        return bytes(out)


def _ler_atlas(jogo):
    p = os.path.join(jogo, "surfaces.pck")
    with abrir_leitura(p) as pk:
        txt, dds = pk.find(ICONES + ".txt"), pk.find(ICONES + ".dds")
        if txt is None or dds is None:
            raise ValueError("o atlas de ícones não está no surfaces.pck")
        return Atlas(pk.read(txt), pk.read(dds))


def _grupos(el):
    r = []
    for maj in sorted(SA.GRUPOS_126):
        if not SA.grupo_visivel(el, maj):
            continue
        subs = [{"id": s, "nome": el.subtipos[s], "acao": el.acao_sub.get(s), "armas": n}
                for (m, s), n in sorted(el.armas_do_tipo.items(), key=lambda kv: el.subtipos[kv[0][1]])
                if m == maj and SA.subtipo_visivel(el, s)]
        r.append({"id": maj, "nome": el.maiores[maj], "classes": list(SA.GRUPOS_126[maj][1]), "subtipos": subs})
    return r


def montar_catalogo(dados, jogo):
    """Catálogo das armas e armas de moda visíveis, mais os ícones usados (lista de RGBA 32×32)."""
    el = SA.Elementos(dados=dados)
    avisos = []
    try:
        atlas = _ler_atlas(jogo)
    except (OSError, PckError, ValueError, struct.error) as ex:
        atlas = None
        avisos.append(f"Os ícones das armas não puderam ser lidos ({ex}).")
    celulas, ordem = {}, []

    def icone(nome):
        if atlas is None:
            return -1
        c = atlas.celula(nome)
        if c is None:
            return -1
        if c not in celulas:
            celulas[c] = len(ordem)
            ordem.append(c)
        return celulas[c]

    armas = [{"id": a.id, "nome": a.nome, "grupo": a.maj, "subtipo": a.sub, "nivel": a.nivel, "icone": icone(a.icone)}
             for a in el.armas if _alvo_ok(el, a)]
    moda = []
    for m in el.armas_moda:
        if not _visual_ok(el, m):
            continue
        grupos = sorted(SA.grupos_do_visual(el, m, True))
        if grupos:
            moda.append({"id": m.id, "nome": m.nome, "acao": m.tipo_acao, "categoria": SA.NOMES_ACAO.get(m.tipo_acao, ""),
                         "grupos": grupos, "tematica": SA.tematica(m), "icone": icone(m.icone)})
    imagens = [atlas.rgba(c) for c in ordem] if atlas else []
    lado = atlas.lw if atlas else 32
    return {"grupos": _grupos(el), "armas": armas, "moda": moda, "acoes": SA.NOMES_ACAO, "avisos": avisos,
            "icone_lado": lado}, imagens


def _folha(imagens, lado):
    n = max(1, len(imagens))
    cols = min(COLUNAS, n)
    linhas = (n + cols - 1) // cols
    w, h = cols * lado, linhas * lado
    buf = bytearray(w * h * 4)
    for k, img in enumerate(imagens):
        x0, y0 = (k % cols) * lado, (k // cols) * lado
        for y in range(lado):
            o = ((y0 + y) * w + x0) * 4
            buf[o:o + lado * 4] = img[y * lado * 4:(y + 1) * lado * 4]
    return _png(w, h, bytes(buf)), cols


def catalogo(dados, jogo, destino):
    """Catálogo em JSON e a folha de ícones em <destino>\\icones_armas.png, com cache pela chave dos arquivos."""
    sp = os.path.join(jogo, "surfaces.pck")
    st = os.stat(sp) if os.path.isfile(sp) else None
    chave = hashlib.sha256(dados).hexdigest() + (f":{st.st_size}:{st.st_mtime_ns}" if st else ":-") + f":{VERSAO_CACHE}"
    os.makedirs(destino, exist_ok=True)
    arq_json, arq_png = os.path.join(destino, "catalogo_armas.json"), os.path.join(destino, "icones_armas.png")
    try:
        with open(arq_json, encoding="utf-8") as f:
            c = json.load(f)
        if c.get("chave") == chave and os.path.isfile(arq_png):
            return dict(c, folha=arq_png, cache=True)
    except (OSError, ValueError):
        pass
    try:
        c, imagens = montar_catalogo(dados, jogo)
    except (ValueError, struct.error) as ex:
        raise ErroMotor("formato_desconhecido", f"O elements.data do jogo não é de um formato suportado ({ex}). "
                                                 "O modo Avançado precisa dele para listar as armas.")
    png, cols = _folha(imagens, c["icone_lado"])
    with open(arq_png + ".tmp", "wb") as f:
        f.write(png)
    os.replace(arq_png + ".tmp", arq_png)
    c.update(chave=chave, colunas=cols)
    with open(arq_json + ".tmp", "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False)
    os.replace(arq_json + ".tmp", arq_json)
    return dict(c, folha=arq_png, cache=False)


# ---------------------------------------------------------------- exportar e importar

def exportar(dados, trocas, destino):
    try:
        el = SA.Elementos(dados=dados)
    except (ValueError, struct.error) as ex:
        raise ErroMotor("formato_desconhecido", f"O elements.data do jogo não é de um formato suportado ({ex}).")
    skins = []
    for t in normalizar(trocas) or []:
        a, v = el.arma_por_id.get(t["alvo"]), el.item(t["origem"])
        skins.append(dict(t, nome_alvo=a.nome if a else "", nome_origem=v.nome if v else ""))
    if not skins:
        raise ErroMotor("sem_skins", "Não há skins para exportar.")
    with open(destino, "w", encoding="utf-8") as f:
        json.dump({"formato": FORMATO_ARQ, "versao": VERSAO_ARQ, "skins": skins}, f, ensure_ascii=False, indent=1)
    return {"arquivo": os.path.abspath(destino), "skins": len(skins)}


def _da_receita(s):
    """Entrada de uma receita skins_armas.json convertida em troca, ou ValueError com o motivo."""
    if s.get("ativo", True) is False:
        raise ValueError("entrada desligada na receita")
    if "modelo" in s:
        raise ValueError("entrada com modelo direto (só ids de armas são aceitos)")
    t = _troca({"alvo": s.get("alvo"), "origem": s.get("origem"), "animacao": bool(s.get("subtipo")),
                "icone": s.get("icone", "manter"), "chao": s.get("chao", "origem")})
    if t is None:
        raise ValueError("entrada com campos inválidos")
    return t


def importar(dados, arquivo):
    """Linhas classificadas (valida, nome_diferente, recusada) e as trocas válidas. Não grava nada."""
    try:
        if os.path.getsize(arquivo) > MAX_ARQUIVO:
            raise ValueError
        with open(arquivo, encoding="utf-8-sig") as f:
            j = json.load(f)
    except (OSError, ValueError):
        raise ErroMotor("arquivo_invalido", "O arquivo não é um .yakskins nem uma receita de skins reconhecida.")
    receita = not (isinstance(j, dict) and j.get("formato") == FORMATO_ARQ)
    if receita and not (isinstance(j, dict) and isinstance(j.get("skins"), list) and "formato" not in j):
        raise ErroMotor("arquivo_invalido", "O arquivo não é um .yakskins nem uma receita de skins reconhecida.")
    if not receita and (j.get("versao") != VERSAO_ARQ or not isinstance(j.get("skins"), list)):
        raise ErroMotor("arquivo_invalido", "O arquivo .yakskins é de uma versão que este Configurador não conhece.")
    if len(j["skins"]) > MAX_TROCAS:
        raise ErroMotor("arquivo_invalido", f"O arquivo tem mais de {MAX_TROCAS} skins.")
    try:
        el = SA.Elementos(dados=dados)
    except (ValueError, struct.error) as ex:
        raise ErroMotor("formato_desconhecido", f"O elements.data do jogo não é de um formato suportado ({ex}).")
    linhas, validas = [], []
    for s in j["skins"]:
        s = s if isinstance(s, dict) else {}
        linha = {"alvo": s.get("alvo"), "origem": s.get("origem"), "nome_alvo": str(s.get("nome_alvo", "")),
                 "nome_origem": str(s.get("nome_origem", ""))}
        try:
            t = _da_receita(s) if receita else _troca(s)
            if t is None:
                raise ValueError("linha com campos inválidos")
            alvo, visual, _s = conferir_troca(el, t)
            linha.update(alvo=alvo.id, origem=visual.id, jogo_alvo=alvo.nome, jogo_origem=visual.nome, troca=t)
            dif = (linha["nome_alvo"] and linha["nome_alvo"] != alvo.nome) or \
                  (linha["nome_origem"] and linha["nome_origem"] != visual.nome)
            linha["situacao"] = "nome_diferente" if dif else "valida"
            validas.append(t)
        except ValueError as ex:
            linha.update(situacao="recusada", motivo=str(ex))
        linhas.append(linha)
    return {"linhas": linhas, "trocas": normalizar(validas), "receita": receita}
