"""Leitura/escrita de pacotes .pck do Perfect World (The Classic PW 1.2.6).

Extraído de trocar_logo_cla.py (o script original não foi alterado).
"""
import os
import struct
import zlib

K1, K2 = 0xA8937462, 0x59374231
GUARD1, GUARD2 = 0xFDFDFEEE, 0xF00DBEEF
ENTRY_SIZE = 0x114  # nome[260] + offset + tamanho + tamanho comprimido + reservado


class PckError(Exception):
    pass


class Pck:
    def __init__(self, path, mode="rb"):
        self.path = path
        self.f = open(path, mode)
        try:
            self._load()
        except Exception:
            self.f.close()
            raise

    def _load(self):
        f = self.f
        f.seek(0, 2)
        size = f.tell()
        if size < 300:
            raise PckError("arquivo pequeno demais para ser um .pck")
        f.seek(size - 8)
        self.count, self.version = struct.unpack("<II", f.read(8))
        self.footer_pos = size - 8 - 4 - 252 - 8 - 8
        f.seek(self.footer_pos)
        guard, _ver, off = struct.unpack("<III", f.read(12))
        if guard != GUARD1:
            raise PckError("assinatura do .pck não reconhecida")
        f.seek(self.footer_pos)
        self.footer = bytearray(f.read())
        if struct.unpack("<I", self.footer[-12:-8])[0] != GUARD2:
            raise PckError("rodapé do .pck não reconhecido")
        self.table_pos = off ^ K1
        if not 0 < self.table_pos < self.footer_pos:
            raise PckError("posição da tabela inválida")
        f.seek(self.table_pos)
        self.entries = []
        for _ in range(self.count):
            n = struct.unpack("<II", f.read(8))[0] ^ K1
            raw = f.read(n)
            self.entries.append(bytearray(raw if n >= ENTRY_SIZE else zlib.decompress(raw)))
        if f.tell() != self.footer_pos:
            raise PckError("tabela de arquivos inconsistente")
        self._index = {self.name(e): e for e in self.entries}

    @staticmethod
    def name(entry):
        return entry[:260].split(b"\0")[0].decode("gbk", "replace").lower()

    def names(self):
        return list(self._index)

    def read(self, entry):
        off, length, clen = struct.unpack("<III", entry[260:272])
        self.f.seek(off)
        data = self.f.read(clen)
        return zlib.decompress(data) if clen < length else data

    def find(self, name):
        return self._index.get(name.lower())

    def read_name(self, name):
        e = self.find(name)
        if e is None:
            raise KeyError(name)
        return self.read(e)

    def replace_files(self, new_files):
        """Grava os novos dados no lugar da tabela antiga e reescreve tabela + rodapé.

        new_files: {nome_minúsculo: bytes}. Nomes ausentes do pacote são ignorados.
        """
        f = self.f
        f.seek(self.table_pos)
        pos = self.table_pos
        for entry in self.entries:
            data = new_files.get(self.name(entry))
            if data is None:
                continue
            comp = zlib.compress(data, 9)
            if len(comp) >= len(data):  # incompressível (ex.: JPG): grava cru
                comp = bytes(data)
            f.write(comp)
            entry[260:272] = struct.pack("<III", pos, len(data), len(comp))
            pos += len(comp)
        new_table = pos
        for entry in self.entries:
            comp = zlib.compress(bytes(entry))
            if len(comp) >= ENTRY_SIZE:
                comp = bytes(entry)
            n = len(comp)
            f.write(struct.pack("<II", n ^ K1, n ^ K1 ^ K2))
            f.write(comp)
        footer = bytearray(self.footer)
        struct.pack_into("<I", footer, 8, new_table ^ K1)
        f.write(footer)
        f.truncate()
        end = f.tell()
        f.seek(4)
        f.write(struct.pack("<I", end))  # cabeçalho guarda o tamanho do arquivo
        f.flush()

    @staticmethod
    def nome_bruto(entry):
        """Nome como gravado no pacote (bytes GBK, caixa original)."""
        return bytes(entry[:260]).split(b"\0")[0]

    def close(self):
        self.f.close()


    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class _Dividido:
    """Arquivo virtual só de leitura: <nome>.pck seguido de <nome>.pkx (pacotes acima de 2 GB)."""

    def __init__(self, partes):
        self.fs = []
        try:
            for p in partes:
                self.fs.append(open(p, "rb"))
        except OSError:
            self.close()
            raise
        self.tam = [os.path.getsize(p) for p in partes]
        self.pos = 0

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else (self.pos + off if whence == 1 else sum(self.tam) + off)
        return self.pos

    def tell(self):
        return self.pos

    def read(self, n=-1):
        if n < 0:
            n = sum(self.tam) - self.pos
        out = bytearray()
        while n > 0:
            base = 0
            for f, t in zip(self.fs, self.tam):
                if self.pos < base + t:
                    f.seek(self.pos - base)
                    b = f.read(min(n, base + t - self.pos))
                    break
                base += t
            else:
                break
            if not b:
                break
            out += b
            self.pos += len(b)
            n -= len(b)
        return bytes(out)

    def close(self):
        for f in self.fs:
            f.close()


def abrir_leitura(path):
    """Abre um .pck só para leitura, juntando o .pkx ao lado quando existir (ex.: models.pck + models.pkx).

    Sem .pkx, equivale a Pck(path)."""
    pkx = os.path.splitext(path)[0] + ".pkx"
    if not os.path.isfile(pkx):
        return Pck(path)
    p = Pck.__new__(Pck)
    p.path = path
    p.f = _Dividido([path, pkx])
    try:
        p._load()
    except Exception:
        p.f.close()
        raise
    return p


LIMITE_PCK = 2**31 - 1  # o formato guarda offsets/tamanho em 32 bits com sinal


def _comprimir(data):
    comp = zlib.compress(data, 6)
    return comp if len(comp) < len(data) else bytes(data)


def _gravar(destino, modelo, blocos):
    """Núcleo de gravação: blocos = iterável de (nome_bruto, tamanho_real, bytes_gravados, entrada_modelo|None)."""
    modelo.f.seek(0)
    cabecalho = bytearray(modelo.f.read(12))
    tabela = []
    with open(destino, "wb") as f:
        f.write(cabecalho)
        pos = 12
        vistos = set()
        for nome, tamanho, comp, molde in blocos:
            chave = nome.lower()
            if chave in vistos:
                raise PckError(f"entrada repetida: {nome!r}")
            vistos.add(chave)
            if len(nome) >= 260:
                raise PckError(f"nome longo demais: {nome!r}")
            if pos + len(comp) > LIMITE_PCK:
                raise PckError("o pacote passaria de 2 GB (limite do formato)")
            f.write(comp)
            entry = bytearray(molde) if molde is not None else bytearray(ENTRY_SIZE)
            if molde is None:
                entry[:len(nome)] = nome
            struct.pack_into("<III", entry, 260, pos, tamanho, len(comp))
            tabela.append(entry)
            pos += len(comp)
        pos_tabela = pos
        for entry in tabela:
            comp = zlib.compress(bytes(entry))
            if len(comp) >= ENTRY_SIZE:
                comp = bytes(entry)
            n = len(comp)
            f.write(struct.pack("<II", n ^ K1, n ^ K1 ^ K2))
            f.write(comp)
        rodape = bytearray(modelo.footer)
        struct.pack_into("<I", rodape, 8, pos_tabela ^ K1)
        struct.pack_into("<I", rodape, len(rodape) - 8, len(tabela))  # contagem
        f.write(rodape)
        fim = f.tell()
        if fim > LIMITE_PCK:
            raise PckError("o pacote passou de 2 GB (limite do formato)")
        f.seek(4)
        f.write(struct.pack("<I", fim))
    return len(tabela)


def gravar_novo(destino, itens, modelo):
    """Grava um .pck novo do zero, em fluxo.

    itens: iterável de (nome_bruto: bytes GBK, dados: bytes). A ordem é preservada.
    modelo: Pck aberto de onde vêm o cabeçalho (12 bytes) e o rodapé (versão, guardas).
    Devolve a quantidade de entradas gravadas.
    """
    return _gravar(destino, modelo, ((n, len(d), _comprimir(d), None) for n, d in itens))


def gravar_com_trocas(destino, base, trocas, novos=()):
    """Grava um .pck = base com algumas entradas trocadas e outras adicionadas, sem recomprimir o resto.

    base: Pck aberto. trocas: {nome_minúsculo: bytes} (devem existir na base).
    novos: iterável de (nome_bruto GBK, bytes) que não existem na base (vão para o fim).
    As entradas não trocadas têm os bytes comprimidos copiados como estão (rápido).
    """
    faltam = [n for n in trocas if base.find(n) is None]
    if faltam:
        raise PckError(f"trocas de entradas que não existem na base: {faltam[:5]}")

    def blocos():
        for e in base.entries:
            nome = Pck.nome_bruto(e)
            data = trocas.get(base.name(e))
            if data is not None:
                yield nome, len(data), _comprimir(data), e
                continue
            off, tamanho, clen = struct.unpack("<III", e[260:272])
            base.f.seek(off)
            yield nome, tamanho, base.f.read(clen), e
        for nome, data in novos:
            if base.find(nome.decode("gbk").lower()) is not None:
                raise PckError(f"entrada nova já existe na base: {nome!r}")
            yield nome, len(data), _comprimir(data), None

    return _gravar(destino, base, blocos())
