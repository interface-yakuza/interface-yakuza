"""Troca de entradas de um .pck por acréscimo: nada do que já existe é sobrescrito.

Cada camada fica depois do fim do arquivo: dados trocados/novos, tabela inteira nova e rodapé novo. O cabeçalho
(tamanho do arquivo) é atualizado por último. Para desfazer, basta truncar e restaurar o cabeçalho.
"""
import hashlib
import os
import struct
import zlib

import _base  # noqa: F401  (põe o pck.py no caminho)
from pck import ENTRY_SIZE, GUARD1, GUARD2, K1, K2, LIMITE_PCK, PckError

TAM_RODAPE = 8 + 4 + 252 + 8 + 8
MAGICO = b"\xef\x23\xca\x4d"


def nome_chave(bruto):
    """Nome como o pck.py compara: GBK, minúsculo."""
    return bytes(bruto).split(b"\0")[0].decode("gbk", "replace").lower()


class Tabela:
    """Cabeçalho, entradas e rodapé de um .pck. Guarda também o registro já comprimido de cada entrada."""

    def __init__(self, f):
        f.seek(0, 2)
        self.tamanho = f.tell()
        if self.tamanho < 300:
            raise PckError("arquivo pequeno demais para ser um .pck")
        f.seek(0)
        self.cabecalho = f.read(12)
        if self.cabecalho[:4] != MAGICO:
            raise PckError("cabeçalho do .pck não reconhecido")
        if struct.unpack("<I", self.cabecalho[4:8])[0] != self.tamanho:
            raise PckError("o tamanho gravado no .pck não confere (arquivo incompleto?)")
        self.pos_rodape = self.tamanho - TAM_RODAPE
        f.seek(self.pos_rodape)
        self.rodape = f.read()
        guarda, _v, off = struct.unpack("<III", self.rodape[:12])
        self.contagem = struct.unpack("<I", self.rodape[-8:-4])[0]
        if guarda != GUARD1 or struct.unpack("<I", self.rodape[-12:-8])[0] != GUARD2:
            raise PckError("rodapé do .pck não reconhecido")
        self.pos_tabela = off ^ K1
        if not 0 < self.pos_tabela < self.pos_rodape:
            raise PckError("posição da tabela inválida")
        f.seek(self.pos_tabela)
        bruto = f.read(self.pos_rodape - self.pos_tabela)
        self.registros, self.entradas, self.indice = [], [], {}
        p = 0
        try:
            for i in range(self.contagem):
                a, b = struct.unpack_from("<II", bruto, p)
                n = a ^ K1
                if b ^ K2 != a:
                    raise PckError("tabela de arquivos inconsistente")
                reg = bruto[p + 8:p + 8 + n]
                e = reg if n >= ENTRY_SIZE else zlib.decompress(reg)
                if len(e) < 272:
                    raise PckError("entrada curta na tabela")
                self.registros.append(reg)
                self.entradas.append(e)
                self.indice[nome_chave(e[:260])] = i
                p += 8 + n
        except (struct.error, zlib.error) as ex:
            raise PckError(f"tabela de arquivos ilegível ({ex})")
        if p != len(bruto):
            raise PckError("tabela de arquivos inconsistente")

    @staticmethod
    def campos(e):
        """(offset, tamanho real, tamanho gravado)."""
        return struct.unpack_from("<III", e, 260)

    def nomes_e_tamanhos(self):
        for nome, i in self.indice.items():
            yield nome, self.campos(self.entradas[i])[1]


def abrir_tabela(path):
    with open(path, "rb") as f:
        return Tabela(f)


def ler_entrada(f, tabela, nome):
    """Conteúdo da entrada. Quando o gravado não é menor que o real (há casos no servidor em que o zlib aumentou o
    arquivo), devolve os bytes como estão, igual ao pck.py."""
    off, tam, clen = Tabela.campos(tabela.entradas[tabela.indice[nome]])
    f.seek(off)
    d = f.read(clen)
    if len(d) != clen:
        raise PckError(f"{nome}: dados além do fim do arquivo")
    if clen >= tam:
        return d
    try:
        dz = zlib.decompressobj()
        d = dz.decompress(d, tam + 1)  # teto: o tamanho real gravado na tabela
        if len(d) > tam or dz.unconsumed_tail:
            raise PckError(f"{nome}: tamanho lido diferente do gravado na tabela")
        d += dz.flush()
    except zlib.error as ex:
        raise PckError(f"{nome}: dados ilegíveis ({ex})")
    if len(d) != tam:
        raise PckError(f"{nome}: tamanho lido diferente do gravado na tabela")
    return d


def impressao(path, pos_tabela, fim=None):
    """sha256 do cabeçalho + tabela e rodapé. Identifica o estado do pacote sem ler os dados.

    fim: calcula como se o arquivo terminasse ali (para reconhecer um pacote com sobra no fim)."""
    with open(path, "rb") as f:
        cab = f.read(12)
        if fim is not None:
            cab = cab[:4] + struct.pack("<I", fim) + cab[8:]
        h = hashlib.sha256(cab)
        f.seek(pos_tabela)
        while True:
            b = f.read(1 << 20 if fim is None else max(0, min(1 << 20, fim - f.tell())))
            if not b:
                return h.hexdigest()
            h.update(b)


def acrescentar(path, itens, ao_avancar=None, remover=()):
    """Acrescenta uma camada e devolve {inicio, fim, pos_tabela, novas, trocadas, removidas}.

    itens: lista de (nome_bruto GBK, tamanho_real, tamanho_gravado, ler), em que ler() devolve os bytes como ficam
    no pacote (comprimidos; crus se os dois tamanhos são iguais). Entradas existentes mantêm nome e reservados.
    remover: nomes (como nome_chave) que a tabela nova deixa de listar. Os dados continuam no arquivo, antes da
    camada, e voltam ao truncar; um nome que o pacote não tem é ignorado.
    """
    remover = {r.lower() for r in remover}
    repetidas = remover & {nome_chave(i[0]) for i in itens}
    if repetidas:
        raise PckError(f"entrada acrescentada e removida na mesma camada: {sorted(repetidas)[0]}")
    with open(path, "r+b") as f:
        t = Tabela(f)
        inicio = t.tamanho
        registros = list(t.registros)
        vistos = set()
        novas = trocadas = 0
        margem = (t.tamanho - t.pos_tabela) + len(itens) * (ENTRY_SIZE + 8)  # pior caso da tabela nova
        if inicio + sum(i[2] for i in itens) + margem > LIMITE_PCK:
            raise PckError("o pacote passaria de 2 GB (limite do formato)")
        f.seek(inicio)
        pos = inicio
        for bruto, tamanho, gravado, ler in itens:
            chave = nome_chave(bruto)
            if chave in vistos:
                raise PckError(f"entrada repetida: {chave}")
            vistos.add(chave)
            if len(bruto) >= 260:
                raise PckError(f"nome longo demais: {chave}")
            dados = ler()
            if len(dados) != gravado:
                raise PckError(f"{chave}: tamanho inesperado dos dados")
            i = t.indice.get(chave)
            if i is None:
                e = bytearray(ENTRY_SIZE)
                e[:len(bruto)] = bruto
                novas += 1
            else:
                e = bytearray(t.entradas[i])
                trocadas += 1
            struct.pack_into("<III", e, 260, pos, tamanho, gravado)
            reg = zlib.compress(bytes(e))
            if len(reg) >= ENTRY_SIZE:
                reg = bytes(e)
            if i is None:
                registros.append(reg)
            else:
                registros[i] = reg
            f.write(dados)
            pos += gravado
            if ao_avancar:
                ao_avancar(gravado)
        pos_tabela = pos
        fora = {t.indice[r] for r in remover if r in t.indice}
        registros = [reg for i, reg in enumerate(registros) if i not in fora]
        buf = bytearray()
        for reg in registros:
            n = len(reg)
            buf += struct.pack("<II", n ^ K1, n ^ K1 ^ K2)
            buf += reg
        rodape = bytearray(t.rodape)
        struct.pack_into("<I", rodape, 8, pos_tabela ^ K1)
        struct.pack_into("<I", rodape, len(rodape) - 8, len(registros))
        buf += rodape
        f.write(buf)
        fim = f.tell()
        f.flush()
        os.fsync(f.fileno())
        f.seek(4)
        f.write(struct.pack("<I", fim))
        f.flush()
        os.fsync(f.fileno())
    return {"inicio": inicio, "fim": fim, "pos_tabela": pos_tabela, "novas": novas, "trocadas": trocadas,
            "removidas": len(fora)}


def marca(f, pos, janela=65536):
    """sha256 dos bytes logo antes de pos: prova de que o arquivo é o mesmo antes de truncar ali."""
    ini = max(12, pos - janela)
    f.seek(ini)
    return hashlib.sha256(f.read(pos - ini)).hexdigest()


def truncar(path, tamanho, cabecalho):
    """Volta o pacote ao tamanho dado (descarta as camadas acrescentadas) e restaura o cabeçalho."""
    with open(path, "r+b") as f:
        f.truncate(tamanho)
        f.seek(0)
        f.write(cabecalho)
        f.flush()
        os.fsync(f.fileno())
