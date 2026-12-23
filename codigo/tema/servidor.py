"""Camada do servidor, fusão de atlas de ícones e remoção de sobras (tema Yakuza).

Montagem (ver DOCUMENTACAO.md):
    pacote = base Yakuza  ⊕  servidor (regras)  ⊕  tema (slots)  ⊖  sobras
"""
import fnmatch
import hashlib
import io
import os
import re
import struct

import numpy as np
from PIL import Image

from pck import Pck, PckError

SEP = "\\"
ATLAS_RE = re.compile(r"^surfaces\\iconset\\iconlist_([^\\]+)\.txt$")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ================================================================ mescla (pacote virtual)

class Mescla:
    """Pacote virtual: entradas da base, do servidor ou em memória, na ordem de gravação.

    Imita a API de leitura do Pck usada pelo tema (find / read / read_name / entries / name)."""

    def __init__(self, base):
        self.base = base
        self.ordem = []      # chaves (nome minúsculo) na ordem de gravação
        self.fonte = {}      # chave -> ("pck", Pck, entry) | ("mem", bytes)
        self.bruto = {}      # chave -> nome bruto (bytes GBK, caixa original)
        for e in base.entries:
            k = base.name(e)
            self.ordem.append(k)
            self.fonte[k] = ("pck", base, e)
            self.bruto[k] = Pck.nome_bruto(e)

    # --- API de leitura compatível com Pck
    @property
    def entries(self):
        return list(self.ordem)

    @staticmethod
    def name(k):
        return k

    def find(self, nome):
        k = nome.lower()
        return k if k in self.fonte else None

    def read(self, k):
        f = self.fonte[k]
        return f[1].read(f[2]) if f[0] == "pck" else f[1]

    def read_name(self, nome):
        k = self.find(nome)
        if k is None:
            raise KeyError(nome)
        return self.read(k)

    def names(self):
        return list(self.ordem)

    # --- edição
    def usar_de(self, pck, entry):
        """Usa a entrada de outro pacote (substitui ou adiciona no final)."""
        k = pck.name(entry)
        if k not in self.fonte:
            self.ordem.append(k)
            self.bruto[k] = Pck.nome_bruto(entry)
        self.fonte[k] = ("pck", pck, entry)

    def definir(self, nome, dados, bruto=None):
        k = nome.lower()
        if k not in self.fonte:
            self.ordem.append(k)
            self.bruto[k] = bruto or nome.encode("gbk")
        self.fonte[k] = ("mem", dados)

    def remover(self, k):
        del self.fonte[k]
        del self.bruto[k]
        self.ordem.remove(k)

    def itens(self, registro=None):
        """(nome_bruto, dados) na ordem; registro[chave] = sha256 de cada um, para conferência."""
        for k in self.ordem:
            d = self.read(k)
            if registro is not None:
                registro[k] = sha(d)
            yield self.bruto[k], d


# ================================================================ atlas de ícones

class Atlas:
    def __init__(self, txt, dds):
        self.txt_bruto, self.dds = txt, bytearray(dds)
        linhas = txt.split(b"\n")
        self.crlf = b"\r\n" in txt
        self.fim_nl = txt.endswith(b"\n")
        cab = [x.strip() for x in linhas[:4]]
        self.w, self.h, self.linhas, self.colunas = (int(x) for x in cab)
        self.nomes = [x.strip(b"\r") for x in linhas[4:]]
        while self.nomes and not self.nomes[-1].strip():
            self.nomes.pop()
        self.indice = {}
        for i, n in enumerate(self.nomes):
            self.indice.setdefault(n.strip().lower(), i)
        (self.H, self.W, _pitch, _depth, self.mips) = struct.unpack_from("<5I", self.dds, 12)
        pf_flags, four, bits = struct.unpack_from("<I4sI", self.dds, 80)
        self.masks = struct.unpack_from("<4I", self.dds, 92)
        if pf_flags & 0x4:
            if four not in (b"DXT1", b"DXT3", b"DXT5"):
                raise PckError(f"atlas com formato {four!r} não suportado")
            self.formato = four.decode()
            self.bloco = 8 if four == b"DXT1" else 16
        elif pf_flags & 0x40 and bits == 32:
            self.formato = "ARGB32"
            self.bloco = None
        else:
            raise PckError(f"atlas com pixel format {pf_flags:#x}/{bits} bits não suportado")
        if self.mips > 1:
            raise PckError("atlas com mais de um nível de mipmap não suportado")

    def chaves(self):
        return set(self.indice)

    def imagem(self):
        im = Image.open(io.BytesIO(bytes(self.dds)))
        # Para os atlas BGRA sem compressão, o decodificador raw lê as linhas inteiras.
        # Os outros formatos e máscaras continuam com o decodificador DDS do Pillow.
        if (self.formato == "ARGB32" and im.mode == "RGBA"
                and self.masks == (0x00ff0000, 0x0000ff00, 0x000000ff, 0xff000000)
                and len(self.dds) == 128 + 4 * self.W * self.H):
            return Image.frombytes("RGBA", im.size, memoryview(self.dds)[128:], "raw", "BGRA")
        im.load()
        return im.convert("RGBA")

    def celula_xy(self, i):
        return (i % self.colunas) * self.w, (i // self.colunas) * self.h

    def capacidade(self):
        return (self.H // self.h) * self.colunas

    def crescer(self, altura_max):
        """Dobra a altura da textura (linhas de blocos/pixels zeradas no fim)."""
        novo_h = self.H * 2
        if novo_h > altura_max:
            raise PckError(f"atlas precisaria de altura {novo_h} (> {altura_max}); ajuste manual necessário")
        extra = (self.W // 4) * ((novo_h - self.H) // 4) * self.bloco if self.bloco else self.W * (novo_h - self.H) * 4
        self.dds.extend(b"\0" * extra)
        struct.pack_into("<I", self.dds, 12, novo_h)
        if self.bloco:
            struct.pack_into("<I", self.dds, 20, (self.W // 4) * (novo_h // 4) * self.bloco)
        self.H = novo_h

    def escrever_celula(self, i, icone):
        """Grava o ícone (RGBA w x h) na célula i, mexendo só nos bytes dessa célula."""
        x0, y0 = self.celula_xy(i)
        icone = icone.convert("RGBA")
        if self.bloco:
            if self.w % 4 or self.h % 4 or x0 % 4 or y0 % 4:
                raise PckError("célula fora da grade de blocos 4x4")
            buf = io.BytesIO()
            icone.save(buf, "DDS", pixel_format=self.formato)
            dados = buf.getvalue()[128:]
            bw, bh = self.w // 4, self.h // 4
            linha_blocos = self.W // 4
            for by in range(bh):
                ori = by * bw * self.bloco
                dst = 128 + ((y0 // 4 + by) * linha_blocos + x0 // 4) * self.bloco
                self.dds[dst:dst + bw * self.bloco] = dados[ori:ori + bw * self.bloco]
        else:
            px = np.asarray(icone, dtype=np.uint32)
            r, g, b, a = px[..., 0], px[..., 1], px[..., 2], px[..., 3]
            val = np.zeros(r.shape, dtype=np.uint32)
            for canal, mask in zip((r, g, b, a), self.masks):
                if mask:
                    shift = (mask & -mask).bit_length() - 1
                    val |= (canal << shift) & mask
            linhas = val.astype("<u4").tobytes()
            passo = self.w * 4
            for yy in range(self.h):
                dst = 128 + ((y0 + yy) * self.W + x0) * 4
                self.dds[dst:dst + passo] = linhas[yy * passo:(yy + 1) * passo]

    def txt(self):
        nl = b"\r\n" if self.crlf else b"\n"
        cab = [str(v).encode() for v in (self.w, self.h, self.linhas, self.colunas)]
        out = nl.join(cab + self.nomes)
        return out + (nl if self.fim_nl else b"")


def fundir_atlas(nome, base_txt, base_dds, srv_txt, srv_dds, altura_max=4096):
    """Devolve (modo, txt, dds, novos_nomes, assinatura_parcial).

    modo: 'servidor' (servidor contém a base), 'base' (base contém o servidor) ou 'fusao'."""
    b = Atlas(base_txt, base_dds)
    s = Atlas(srv_txt, srv_dds)
    kb, ks = b.chaves(), s.chaves()
    if ks == kb:  # mesmos ícones dos dois lados: a base vence
        return "base", base_txt, base_dds, [], None
    if ks >= kb:
        novos = sorted(ks - kb)
        if not novos and srv_txt == base_txt and srv_dds == base_dds:
            return "base", base_txt, base_dds, [], None
        return "servidor", srv_txt, srv_dds, novos, sha(srv_txt) + sha(srv_dds)
    if kb >= ks:
        return "base", base_txt, base_dds, [], None
    if (b.w, b.h) != (s.w, s.h):
        raise PckError(f"{nome}: células de tamanhos diferentes ({b.w}x{b.h} x {s.w}x{s.h})")
    chaves_novas = ks - kb
    faltam = [n for n in s.nomes if n.strip().lower() in chaves_novas]
    vistos, novos = set(), []
    for n in faltam:
        k = n.strip().lower()
        if k not in vistos:
            vistos.add(k)
            novos.append(n)
    img_s = s.imagem()
    h = hashlib.sha256()
    proximo = len(b.nomes)
    for n in novos:
        while proximo >= b.capacidade():
            b.crescer(altura_max)
        x, y = s.celula_xy(s.indice[n.strip().lower()])
        icone = img_s.crop((x, y, x + s.w, y + s.h))
        b.escrever_celula(proximo, icone)
        b.nomes.append(n)
        b.indice[n.strip().lower()] = proximo
        h.update(n + icone.tobytes())
        proximo += 1
    b.linhas = max(b.linhas, -(-len(b.nomes) // b.colunas))
    return "fusao", b.txt(), bytes(b.dds), [n.strip() for n in novos], h.hexdigest()


def conferir_atlas(nome, base_txt, base_dds, srv_txt, srv_dds, txt, dds, modo):
    """Confere o atlas final: ícones da base intactos e ícones novos iguais aos do servidor."""
    final = Atlas(txt, dds)
    img_f = final.imagem()
    for rot, (t, d), tol in (("base", (base_txt, base_dds), 0 if modo == "fusao" else None),
                             ("servidor", (srv_txt, srv_dds), 14)):
        if tol is None:
            continue
        orig = Atlas(t, d)
        img_o = orig.imagem()
        chaves = orig.chaves() if rot == "base" else (orig.chaves() - Atlas(base_txt, base_dds).chaves())
        for k in chaves:
            xo, yo = orig.celula_xy(orig.indice[k])
            xf, yf = final.celula_xy(final.indice[k])
            a = np.asarray(img_o.crop((xo, yo, xo + orig.w, yo + orig.h)), int)
            b = np.asarray(img_f.crop((xf, yf, xf + final.w, yf + final.h)), int)
            dif = np.abs(a - b).mean()
            if dif > tol:
                raise PckError(f"{nome}: ícone {k!r} ({rot}) diferente após a fusão (diferença {dif:.1f})")
    return True


def previa_icones(novos_por_atlas, destino):
    """Folha com os ícones adicionados (2x) e os nomes."""
    from PIL import ImageDraw
    itens = [(a, n, im) for a, lst in novos_por_atlas.items() for n, im in lst]
    if not itens:
        return None
    cols, cw, ch = 6, 300, 76
    linhas = -(-len(itens) // cols)
    folha = Image.new("RGB", (cols * cw, linhas * ch + 10), (25, 25, 25))
    d = ImageDraw.Draw(folha)
    for i, (a, n, im) in enumerate(itens):
        x, y = (i % cols) * cw + 6, (i // cols) * ch + 6
        ic = im.resize((im.width * 2, im.height * 2), Image.NEAREST) if im.width <= 32 else im
        fundo = Image.new("RGBA", ic.size, (60, 60, 60, 255))
        fundo.alpha_composite(ic)
        folha.paste(fundo.convert("RGB"), (x, y))
        d.text((x + ic.width + 6, y + 4), a, fill=(230, 60, 60))
        d.text((x + ic.width + 6, y + 22), n.decode("gbk", "replace")[-34:], fill=(220, 220, 220))
    folha.save(destino)
    return destino


# ================================================================ camada do servidor

def montar_camada_servidor(mescla, srv, cfg):
    """Aplica a camada do servidor na mescla do surfaces.pck. Devolve o relatório."""
    rel = {"novos": [], "sempre": [], "atlas": {}, "so_do_servidor": [], "descartados": [], "assinatura": None}
    partes = []
    base_chaves = set(mescla.ordem)
    srv_idx = {srv.name(e): e for e in srv.entries}
    sempre = [p.lower() for p in cfg.get("sempre_do_servidor", [])]
    altura_max = cfg.get("atlas_altura_max", 4096)
    novos_icones = {}

    # 1) atlas: pares iconlist_<nome>.txt/.dds presentes nos dois lados
    atlas_tratados = set()
    for k in sorted(srv_idx):
        m = ATLAS_RE.match(k)
        if not m:
            continue
        dds_k = k[:-4] + ".dds"
        if k not in base_chaves or dds_k not in base_chaves or dds_k not in srv_idx:
            continue  # só de um lado: cai na regra geral (novo) ou fica da base
        nome = m.group(1)
        bt, bd = mescla.read_name(k), mescla.read_name(dds_k)
        st, sd = srv.read(srv_idx[k]), srv.read(srv_idx[dds_k])
        modo, txt, dds, novos, ass = fundir_atlas(nome, bt, bd, st, sd, altura_max)
        if modo != "base":
            conferir_atlas(nome, bt, bd, st, sd, txt, dds, modo)
            mescla.definir(k, txt)
            mescla.definir(dds_k, dds)
            partes.append(f"atlas:{nome}:{ass}")
            # recorte dos ícones novos para a prévia
            fin = Atlas(txt, dds)
            img = fin.imagem()
            lst = []
            for n in novos[:300]:
                i = fin.indice.get(n.lower() if isinstance(n, bytes) else n)
                if i is None:
                    continue
                x, y = fin.celula_xy(i)
                lst.append((n if isinstance(n, bytes) else n, img.crop((x, y, x + fin.w, y + fin.h))))
            novos_icones[nome] = lst
        rel["atlas"][nome] = {"modo": modo, "novos": len(novos)}
        atlas_tratados.update((k, dds_k))

    # 2) sempre do servidor
    for k in sempre:
        if k in srv_idx:
            mescla.usar_de(srv, srv_idx[k])
            rel["sempre"].append(k)
            partes.append(f"sempre:{k}:{sha(srv.read(srv_idx[k]))}")

    # 3) só do servidor: entra o arquivo do servidor; o que existe só na base sai do pacote
    so = cfg.get("so_do_servidor", [])
    if so:
        rel["so_do_servidor"] = sorted(k for k in srv_idx if _casa(k, so))
        if not rel["so_do_servidor"]:
            raise PckError(f"o surfaces.pck da origem não tem nenhum arquivo de {so}")
        for k in rel["so_do_servidor"]:
            mescla.usar_de(srv, srv_idx[k])
            partes.append(f"so:{k}:{sha(srv.read(srv_idx[k]))}")
        rel["descartados"] = sorted(k for k in mescla.ordem if _casa(k, so) and k not in srv_idx)
        for k in rel["descartados"]:
            mescla.remover(k)

    # 4) arquivos que só o servidor tem
    for k in sorted(set(srv_idx) - base_chaves):
        if k in atlas_tratados or k in rel["so_do_servidor"]:
            continue
        mescla.usar_de(srv, srv_idx[k])
        rel["novos"].append(k)
        partes.append(f"novo:{k}:{sha(srv.read(srv_idx[k]))}")

    rel["assinatura"] = sha("\n".join(sorted(partes)).encode())
    rel["_icones"] = novos_icones
    return rel


# ================================================================ sobras

def _casa(nome, padroes):
    return any(fnmatch.fnmatchcase(nome, p.lower()) or fnmatch.fnmatchcase(nome, p.lower() + SEP + "*")
               for p in padroes)


def _texto(d):
    return (d[2:].decode("utf-16-le", "ignore") if d[:2] == b"\xff\xfe" else d.decode("gbk", "ignore")).lower()


def xml_inalcancaveis(mescla, exe_path=None, do_servidor=()):
    """.xml da versão base (que o servidor não tem) que nenhuma lista de janelas (.dcf) alcança,
    direta ou indiretamente (sub-janelas). Nomes citados no ElementClient.exe também são preservados."""
    do_servidor = set(do_servidor)
    textos = {k: _texto(mescla.read(k)) for k in mescla.ordem
              if k.endswith((".dcf", ".xml", ".dtf", ".stf", ".ini", ".txt", ".htf"))}
    por_base = {}
    for k in mescla.ordem:
        if k.endswith(".xml"):
            por_base.setdefault(os.path.splitext(k.split(SEP)[-1])[0], []).append(k)
    fila = [k for k in mescla.ordem if k.endswith(".dcf")]
    alcancados = set(fila)
    while fila:
        k = fila.pop()
        for tok in set(re.findall(r"[a-z0-9_\-]+", textos.get(k, ""))):
            for alvo in por_base.get(tok, []):
                if alvo not in alcancados:
                    alcancados.add(alvo)
                    fila.append(alvo)
    exe = b""
    if exe_path and os.path.isfile(exe_path):
        with open(exe_path, "rb") as f:
            exe = f.read().lower()
    fora = []
    for k in mescla.ordem:
        if not k.endswith(".xml") or k in alcancados or k in do_servidor:
            continue
        arq = k.split(SEP)[-1].encode()
        if exe and (arq in exe or arq.decode().encode("utf-16-le") in exe):
            continue
        fora.append(k)
    return fora


def remover_sobras(mescla, padroes, protegidos, xml_regra=False, exe_path=None, do_servidor=()):
    """Remove da mescla as entradas das regras. Aborta se alguma for protegida (slot/layout do tema)."""
    alvo = [k for k in mescla.ordem if _casa(k, padroes)]
    if xml_regra:
        alvo += [k for k in xml_inalcancaveis(mescla, exe_path, do_servidor) if k not in alvo]
    conflito = sorted(set(alvo) & set(protegidos))
    if conflito:
        raise PckError("regra de sobras atinge arquivos do tema: " + ", ".join(conflito[:10]))
    for k in alvo:
        mescla.remover(k)
    return alvo
