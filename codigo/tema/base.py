"""Base de empacotamento guardada como diferença do servidor.

A montagem do tema parte de quatro pacotes "base" (surfaces, interfaces, gfx e trees). Em vez de guardar os pacotes
inteiros, o pacote de dados guarda, por pacote:

- a lista completa da base, na ordem: nome (bytes GBK), tamanho, SHA-256 do conteúdo e a classe da entrada;
- os dados só das entradas que o servidor não tem iguais e que a montagem precisa de verdade.

Classes:
    s  igual ao servidor de referência: sem dados; a recriação lê do servidor (se mudou, segue o servidor e avisa)
    d  guardada como está (bytes já comprimidos, como no pacote de partida)
    m  molde neutro: o tema substitui o conteúdo inteiro, ou a montagem a remove; guarda só um arquivo do mesmo tipo,
       formato e tamanho, preto e com o alfa zerado, para a entrada continuar existindo

Arquivos em entradas\\base\\dados\\:
    base.json             formato, servidor de referência, cabeçalho e rodapé de cada pacote, SHA-256 de cada arquivo
    <pacote>.idx          lista completa (JSON comprimido): [nome_hex, tamanho, sha256, classe, offset, gravado]
    <pacote>.dados.NNN    dados das classes d e m, em partes de até 50 MB (offset contínuo entre as partes)

A recriação grava saida\\base\\<pacote>.pck na ordem da lista e guarda saida\\base\\base.json com o que usou, para
reaproveitar enquanto o servidor e os dados não mudarem. Nada aqui altera a base de partida, o servidor ou as versões.
"""
import datetime
import hashlib
import io
import json
import os
import struct
import zlib

from pck import Pck, PckError, _gravar

FORMATO = 1
PACOTES = ("surfaces.pck", "interfaces.pck", "gfx.pck", "trees.pck")
PARTE_MAX = 50 * 1000 * 1000
MANIFESTO = "base.json"


class ErroBase(Exception):
    pass


def sha256(dados):
    return hashlib.sha256(dados).hexdigest()


def sha_arquivo(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def _bruto(p, e):
    """(tamanho real, bytes gravados) de uma entrada, sem descomprimir."""
    off, tam, clen = struct.unpack("<III", e[260:272])
    p.f.seek(off)
    return tam, p.f.read(clen)


def _conteudo(tam, gravado):
    return zlib.decompress(gravado) if len(gravado) < tam else gravado


def _comprimir(dados):
    comp = zlib.compress(dados, 9)
    return comp if len(comp) < len(dados) else bytes(dados)


# ---------------------------------------------------------------- moldes neutros

def _molde_dds(d, opaco):
    if len(d) < 128 or d[:4] != b"DDS ":
        return None
    cab = 128 + (20 if d[84:88] == b"DX10" else 0)
    fourcc = d[84:88]
    n = len(d) - cab
    if opaco and fourcc in (b"DXT2", b"DXT3"):  # bloco de 16 bytes: alfa explícito (8) + cor (8)
        corpo = (b"\xff" * 8 + bytes(8)) * (n // 16) + bytes(n % 16)
    elif opaco and fourcc in (b"DXT4", b"DXT5"):  # alfa0 = alfa1 = 255, índices 0
        corpo = (b"\xff\xff" + bytes(14)) * (n // 16) + bytes(n % 16)
    elif opaco and fourcc == b"\0\0\0\0" and struct.unpack_from("<I", d, 88)[0] == 32:  # BGRA cru
        mascara_a = struct.unpack_from("<I", d, 104)[0]
        px = mascara_a.to_bytes(4, "little") if mascara_a else bytes(4)
        corpo = px * (n // 4) + bytes(n % 4)
    else:  # DXT1 zerado já é preto opaco; os demais ficam com o alfa zerado
        corpo = bytes(n)
    return d[:cab] + corpo


def _molde_tga(d, opaco):
    if len(d) < 18:
        return None
    id_len, cmap_tipo, tipo = d[0], d[1], d[2]
    cmap_len, cmap_bits = struct.unpack_from("<H", d, 5)[0], d[7]
    larg, alt, bits = struct.unpack_from("<HH", d, 12) + (d[16],)
    cab = 18 + id_len + (cmap_len * ((cmap_bits + 7) // 8) if cmap_tipo else 0)
    bpp = (bits + 7) // 8
    if not bpp or cab > len(d):
        return None
    px = bytes(bpp)
    if opaco and bits == 32:
        px = b"\0\0\0\xff"
    elif opaco and bits == 16:
        px = b"\x00\x80"
    if tipo in (1, 2, 3):  # o que vem depois dos pixels (área de extensão, rodapé do TGA 2.0) fica igual
        fim = cab + larg * alt * bpp
        return d[:cab] + px * (larg * alt) + d[fim:]
    if tipo in (9, 10, 11):  # RLE: pacotes de repetição de até 128 pixels, sem atravessar a linha
        linha = bytearray()
        resto = larg
        while resto:
            n = min(128, resto)
            linha += bytes([0x80 | (n - 1)]) + px
            resto -= n
        return d[:cab] + bytes(linha) * alt
    return None


def _molde_pil(d, formato, opaco):
    from PIL import Image
    im = Image.open(io.BytesIO(d))
    modo = im.mode if im.mode in ("RGB", "RGBA", "L", "LA") else ("RGBA" if "A" in im.getbands() else "RGB")
    if formato == "JPEG" and modo not in ("RGB", "L"):
        modo = "RGB"
    cor = 0
    if opaco and modo in ("RGBA", "LA"):
        cor = (0, 0, 0, 255) if modo == "RGBA" else (0, 255)
    buf = io.BytesIO()
    Image.new(modo, im.size, cor).save(buf, formato)
    return buf.getvalue()


def _propriedades(dados):
    """(tamanho, formato, transparente) como a montagem confere, ou None se não for imagem legível."""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(dados))
        im.load()
    except Exception:  # noqa: BLE001
        return None
    transp = False
    if "A" in im.getbands():
        transp = im.getchannel("A").getextrema()[0] < 250
    return im.size, im.format, transp


IMAGENS = {"dds": "dds", "tga": "tga", "jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "bmp": "BMP"}


def molde(nome, dados):
    """Arquivo neutro do mesmo tipo, formato, tamanho e transparência, preto e sem a imagem antiga.

    Devolve None quando não dá para fazer um molde de imagem fiel (aí a entrada fica guardada como está). Arquivos que
    não são imagem viram vazios."""
    ext = nome.rsplit(".", 1)[-1].lower() if "." in nome else ""
    if ext not in IMAGENS:
        return b""
    orig = _propriedades(dados)
    if orig is None:
        return b""  # não é uma imagem legível: a montagem não pode depender do conteúdo
    opaco = not orig[2]
    try:
        if ext == "dds":
            r = _molde_dds(dados, opaco)
        elif ext == "tga":
            r = _molde_tga(dados, opaco)
        else:
            r = _molde_pil(dados, IMAGENS[ext], opaco)
    except Exception:  # noqa: BLE001
        r = None
    if r is None or _propriedades(r) != orig:
        return None
    return r


# ---------------------------------------------------------------- partes dos dados

class Partes:
    """Leitura por offset contínuo de <pacote>.dados.001, .002…"""

    def __init__(self, arquivos):
        self.arquivos = arquivos
        self.inicios, pos = [], 0
        for a in arquivos:
            self.inicios.append(pos)
            pos += os.path.getsize(a)
        self.total = pos
        self._abertos = {}

    def ler(self, offset, n):
        if offset < 0 or offset + n > self.total:
            raise ErroBase("dados da base fora do tamanho das partes")
        out = bytearray()
        i = max(k for k, ini in enumerate(self.inicios) if ini <= offset) if self.arquivos else 0
        while n:
            f = self._abertos.get(i) or self._abertos.setdefault(i, open(self.arquivos[i], "rb"))
            f.seek(offset - self.inicios[i])
            b = f.read(n)
            if not b:
                raise ErroBase("dados da base truncados")
            out += b
            n -= len(b)
            offset += len(b)
            i += 1
        return bytes(out)

    def fechar(self):
        for f in self._abertos.values():
            f.close()
        self._abertos.clear()


class _Escritor:
    def __init__(self, pasta, pacote):
        self.pasta, self.pacote = pasta, pacote
        self.arquivos, self.f, self.pos, self.na_parte = [], None, 0, 0

    def escrever(self, dados):
        off = self.pos
        mv = memoryview(dados)
        while len(mv):
            if self.f is None or self.na_parte >= PARTE_MAX:
                self._nova()
            n = min(len(mv), PARTE_MAX - self.na_parte)
            self.f.write(mv[:n])
            mv = mv[n:]
            self.na_parte += n
            self.pos += n
        return off

    def _nova(self):
        if self.f:
            self.f.close()
        nome = f"{self.pacote}.dados.{len(self.arquivos) + 1:03d}"
        self.arquivos.append(nome)
        self.f = open(os.path.join(self.pasta, nome), "wb")
        self.na_parte = 0

    def fechar(self):
        if self.f:
            self.f.close()


# ---------------------------------------------------------------- geração

def classificar(nome, sha, srv_sha, final_sha, guardar=()):
    """Classe de uma entrada da base.
    srv_sha: SHA-256 da entrada no servidor (ou None); final_sha: na montagem feita com a base de partida (None se a
    montagem a remove); guardar: nomes (minúsculos) que precisam do original (achados pela prova de igualdade)."""
    if sha == srv_sha:
        return "s"
    if nome in guardar or final_sha == sha:
        return "d"
    return "m"


def gerar(base_dir, servidor_dir, final_dir, destino, assinatura, versao, guardar=(), log=print):
    """Gera o pacote de dados em destino (pasta nova ou vazia).

    base_dir: pacotes da base de partida; servidor_dir: instalação do servidor de referência;
    final_dir: {pacote: caminho} dos pacotes da última montagem feita com a base de partida (o trees.pck é a própria
    base); assinatura/versao: do servidor de referência e da versão publicada com ele. Devolve o relatório."""
    if os.path.isdir(destino) and os.listdir(destino):
        raise ErroBase(f"{destino} não está vazia; nada foi gravado")
    tmp = destino + ".tmp"
    if os.path.isdir(tmp):
        for n in os.listdir(tmp):
            os.remove(os.path.join(tmp, n))
    os.makedirs(tmp, exist_ok=True)
    if isinstance(guardar, dict):  # {pacote: nomes} ou nomes valendo para todos os pacotes
        guardar = {p: {g.lower() for g in guardar.get(p, ())} for p in PACOTES}
    else:
        guardar = {p: {g.lower() for g in guardar} for p in PACOTES}
    antes = {(d, p): _carimbo(os.path.join(d, p)) for d in (base_dir, servidor_dir) for p in PACOTES
             if os.path.isfile(os.path.join(d, p))}
    meta = {"formato": FORMATO, "gerado_em": datetime.datetime.now().isoformat(timespec="seconds"),
            "servidor": {"assinatura": assinatura, "versao": versao}, "pacotes": {}, "arquivos": {}}
    rel = {}
    for pacote in PACOTES:
        log(f"  {pacote}...")
        with Pck(os.path.join(base_dir, pacote)) as b, Pck(os.path.join(servidor_dir, pacote)) as s:
            final = final_dir.get(pacote)
            fp = Pck(final) if final else None
            try:
                esc = _Escritor(tmp, pacote)
                lista, cont = [], {"s": 0, "d": 0, "m": 0}
                bytes_d = bytes_m = 0
                antigas = []
                sem_molde = []
                try:
                    for e in b.entries:
                        nome = b.name(e)
                        tam, grav = _bruto(b, e)
                        dados = _conteudo(tam, grav)
                        sha = sha256(dados)
                        es = s.find(nome)
                        srv_sha = sha256(s.read(es)) if es is not None else None
                        if fp is None:
                            final_sha = sha
                        else:
                            ef = fp.find(nome)
                            final_sha = sha256(fp.read(ef)) if ef is not None else None
                        c = classificar(nome, sha, srv_sha, final_sha, guardar[pacote])
                        neutro = molde(nome, dados) if c == "m" else None
                        if c == "m" and neutro is None:
                            c = "d"  # sem molde fiel (tamanho, formato ou transparência): guarda o original
                            sem_molde.append(nome)
                        off = gv = 0
                        if c == "d":
                            off, gv = esc.escrever(grav), len(grav)
                            bytes_d += gv
                            if final_sha is not None and final_sha != sha:
                                antigas.append(nome)
                        elif c == "m":
                            mc = _comprimir(neutro)
                            off, gv = esc.escrever(mc), len(mc)
                            bytes_m += gv
                            tam = len(neutro)
                        lista.append([bytes(Pck.nome_bruto(e)).hex(), tam, sha, c, off, gv])
                        cont[c] += 1
                finally:
                    esc.fechar()
            finally:
                if fp:
                    fp.close()
            b.f.seek(0)
            cab = b.f.read(12)
            idx = zlib.compress(json.dumps(lista, separators=(",", ":")).encode(), 9)
            with open(os.path.join(tmp, pacote + ".idx"), "wb") as f:
                f.write(idx)
            meta["pacotes"][pacote] = {"cabecalho": cab.hex(), "rodape": bytes(b.footer).hex(),
                                       "entradas": len(lista), "partes": esc.arquivos}
            rel[pacote] = dict(cont, bytes_guardados=bytes_d, bytes_moldes=bytes_m, antes_das_edicoes=antigas,
                               sem_molde_fiel=sem_molde)
            log(f"    {cont['s']} iguais ao servidor, {cont['d']} guardadas ({bytes_d / 1e6:.1f} MB), "
                f"{cont['m']} moldes ({bytes_m / 1e6:.2f} MB)")
    for n in sorted(os.listdir(tmp)):
        if n != MANIFESTO:
            meta["arquivos"][n] = sha_arquivo(os.path.join(tmp, n))
    with open(os.path.join(tmp, MANIFESTO), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    _conferir_intactas(antes)
    if os.path.isdir(destino):
        os.rmdir(destino)
    os.replace(tmp, destino)
    return rel


def _carimbo(path):
    st = os.stat(path)
    return (st.st_size, st.st_mtime_ns)


def _conferir_intactas(antes):
    for (pasta, p), c in antes.items():
        a = os.path.join(pasta, p)
        if _carimbo(a) != c:
            raise ErroBase(f"{a} mudou durante a geração")


# ---------------------------------------------------------------- leitura e conferência

def ler_manifesto(dados_dir):
    p = os.path.join(dados_dir, MANIFESTO)
    if not os.path.isfile(p):
        raise ErroBase(f"falta o pacote de dados da base ({p})")
    with open(p, encoding="utf-8") as f:
        meta = json.load(f)
    if meta.get("formato") != FORMATO:
        raise ErroBase("o pacote de dados da base é de outro formato")
    return meta


def conferir(dados_dir, meta=None):
    """Confere cada arquivo do pacote de dados com o base.json. Devolve o manifesto."""
    meta = meta or ler_manifesto(dados_dir)
    ruins = []
    for n, esp in meta["arquivos"].items():
        p = os.path.join(dados_dir, n)
        if not os.path.isfile(p) or sha_arquivo(p) != esp:
            ruins.append(n)
    if ruins:
        raise ErroBase("arquivos do pacote de dados da base não conferem com o base.json: " + ", ".join(ruins))
    return meta


def ler_lista(dados_dir, pacote):
    with open(os.path.join(dados_dir, pacote + ".idx"), "rb") as f:
        return json.loads(zlib.decompress(f.read()))


# ---------------------------------------------------------------- recriação

class _Modelo:
    """Cabeçalho e rodapé guardados, no formato que pck._gravar espera."""

    def __init__(self, cabecalho, rodape):
        self.f = io.BytesIO(cabecalho)
        self.footer = bytearray(rodape)


def _estado(dados_dir, servidor_dir, meta):
    return {"dados": meta["arquivos"],
            "servidor": {p: list(_carimbo(os.path.join(servidor_dir, p))) for p in PACOTES
                         if os.path.isfile(os.path.join(servidor_dir, p))}}


def recriar(dados_dir, servidor_dir, destino, log=print, forcar=False):
    """Grava destino\\<pacote>.pck a partir do servidor e do pacote de dados. Reaproveita se nada mudou.
    Devolve {"reaproveitada": bool, "avisos": [...]}."""
    meta = conferir(dados_dir)
    os.makedirs(destino, exist_ok=True)
    marca = os.path.join(destino, MANIFESTO)
    estado = _estado(dados_dir, servidor_dir, meta)
    if not forcar and os.path.isfile(marca):
        with open(marca, encoding="utf-8") as f:
            ant = json.load(f)
        if ant.get("estado") == estado and all(
                os.path.isfile(os.path.join(destino, p))
                and list(_carimbo(os.path.join(destino, p))) == ant["pacotes"].get(p) for p in PACOTES):
            return {"reaproveitada": True, "avisos": ant.get("avisos", [])}
    if os.path.isfile(marca):
        os.remove(marca)
    avisos, carimbos = [], {}
    for pacote in PACOTES:
        info = meta["pacotes"][pacote]
        lista = ler_lista(dados_dir, pacote)
        partes = Partes([os.path.join(dados_dir, n) for n in info["partes"]])
        srv_path = os.path.join(servidor_dir, pacote)
        try:
            with Pck(srv_path) as srv:
                def blocos():
                    for nome_hex, tam, sha, c, off, gv in lista:
                        bruto = bytes.fromhex(nome_hex)
                        chave = bruto.decode("gbk", "replace").lower()
                        if c in ("d", "m"):
                            grav = partes.ler(off, gv)
                            if c == "d" and sha256(_conteudo(tam, grav)) != sha:
                                raise ErroBase(f"{pacote}: {chave} não confere com a lista da base")
                            yield bruto, tam, grav, None
                            continue
                        es = srv.find(chave)
                        if es is None:
                            avisos.append(f"{pacote}: {chave} sumiu do servidor (fica de fora)")
                            continue
                        t, grav = _bruto(srv, es)
                        if sha256(_conteudo(t, grav)) != sha:
                            avisos.append(f"{pacote}: {chave} mudou no servidor (segue o servidor)")
                        yield bruto, t, grav, None

                tmp = os.path.join(destino, pacote + ".tmp")
                n = _gravar(tmp, _Modelo(bytes.fromhex(info["cabecalho"]), bytes.fromhex(info["rodape"])), blocos())
        finally:
            partes.fechar()
        os.replace(tmp, os.path.join(destino, pacote))
        carimbos[pacote] = list(_carimbo(os.path.join(destino, pacote)))
        log(f"  {pacote}: {n} entradas")
    with open(marca, "w", encoding="utf-8") as f:
        json.dump({"estado": estado, "pacotes": carimbos, "avisos": avisos,
                   "recriada_em": datetime.datetime.now().isoformat(timespec="seconds")}, f, ensure_ascii=False,
                  indent=1)
    return {"reaproveitada": False, "avisos": avisos}


def comparar_servidor(dados_dir, servidor_dir):
    """Entradas 'iguais ao servidor' (classe s) que mudaram ou sumiram no servidor: [(pacote, nome, 'mudou'|'sumiu')]."""
    r = []
    for pacote in PACOTES:
        with Pck(os.path.join(servidor_dir, pacote)) as srv:
            for nome_hex, _tam, sha, c, _o, _g in ler_lista(dados_dir, pacote):
                if c != "s":
                    continue
                chave = bytes.fromhex(nome_hex).decode("gbk", "replace").lower()
                es = srv.find(chave)
                if es is None:
                    r.append((pacote, chave, "sumiu"))
                elif sha256(srv.read(es)) != sha:
                    r.append((pacote, chave, "mudou"))
    return r
