"""Leitura do conteúdo que o instalador leva (gerado por codigo\\instalador\\gerar_conteudo.py).

conteudo.json            versão, edição, opções, base do servidor e sha256 de cada arquivo
tema\\<pacote>.idx        índice das entradas mudadas/novas (JSON comprimido)
tema\\<pacote>.dados      as entradas, já comprimidas como no pacote publicado
tema\\<pacote>.rem        nomes que a versão não tem e o servidor tem (só interfaces.pck): a camada os tira da tabela
gfx\\efeitos.json         efeitos do gfx.pck e as entradas de cada um
base\\<pacote>.man        manifesto da base do servidor (nome e tamanho de cada entrada, em resumo)
minimapa\\<tamanho>\\      map.xml e minimapdir.tga de cada tamanho que difere do tema
"""
import hashlib
import json
import os
import re
import zlib

from _base import ErroMotor
import estado as E

FORMATO = 1


def resumo_nome(nome):
    return hashlib.blake2b(nome.encode("utf-8"), digest_size=7).digest()


def assinatura_interfaces(tabela):
    """Identifica um interfaces.pck da interface, com qualquer tamanho de minimapa (o map.xml fica de fora)."""
    h = hashlib.sha256()
    for n, t in sorted(tabela.nomes_e_tamanhos()):
        if n != "interfaces\\map.xml":
            h.update(f"{n}|{t}\n".encode("utf-8"))
    return h.hexdigest()


def gerar_manifesto(nomes_e_tamanhos):
    """bytes: resumo do nome (7) + tamanho real (4), por entrada."""
    return zlib.compress(b"".join(sorted(resumo_nome(n) + t.to_bytes(4, "little") for n, t in nomes_e_tamanhos)), 9)


def ler_manifesto(dados):
    b = zlib.decompress(dados)
    return {b[i:i + 7]: int.from_bytes(b[i + 7:i + 11], "little") for i in range(0, len(b), 11)}


class Conteudo:
    def __init__(self, pasta):
        self.pasta = pasta
        arq = os.path.join(pasta, "conteudo.json")
        if not os.path.isfile(arq):
            raise ErroMotor("conteudo_ausente", "Os arquivos do instalador não foram encontrados. Instale de novo.")
        self.info = E.ler_json(arq)
        if self.info.get("formato") != FORMATO:
            raise ErroMotor("conteudo_invalido", "Os arquivos do instalador são de outra versão. Instale de novo.")
        self.versao = self.info["versao"]
        self._indices = {}
        self.extensoes = []   # extensões (.yakext) ativas, anexadas por quem usa o motor

    def anexar_extensoes(self, extensoes):
        """As opções das extensões entram como '<id>.<opção>' e as operações delas entram no plano."""
        self.extensoes = list(extensoes)

    def caminho(self, rel):
        return os.path.join(self.pasta, *rel.split("/"))

    def tem(self, rel):
        return rel in self.info["arquivos"]

    def sha(self, rel):
        return self.info["arquivos"][rel]["sha256"]

    def ler(self, rel):
        with open(self.caminho(rel), "rb") as f:
            return f.read()

    def conferir(self, rels=None):
        """Confere tamanho e sha256 dos arquivos do conteúdo antes de qualquer alteração."""
        for rel in (rels if rels is not None else self.info["arquivos"]):
            esp = self.info["arquivos"][rel]
            p = self.caminho(rel)
            if not os.path.isfile(p) or os.path.getsize(p) != esp["tamanho"] or E.sha_arquivo(p) != esp["sha256"]:
                raise ErroMotor("conteudo_corrompido", f"Um arquivo do instalador está faltando ou corrompido ({rel}). "
                                                       "Instale de novo.")

    def indice(self, pacote):
        """Lista de dict(nome_bruto, tamanho, gravado, offset, sha1) das entradas que o tema troca no pacote."""
        if pacote not in self._indices:
            bruto = json.loads(zlib.decompress(self.ler(f"tema/{pacote}.idx")))
            self._indices[pacote] = [dict(nome_bruto=bytes.fromhex(n), tamanho=t, gravado=g, offset=o, sha1=s)
                                     for n, t, g, o, s in bruto]
        return self._indices[pacote]

    def manifesto(self, pacote):
        return ler_manifesto(self.ler(f"base/{pacote}.man"))

    @property
    def id(self):
        """Identifica o conteúdo, mesmo com o número de versão igual."""
        return self.info.get("id")

    def json(self, rel):
        return json.loads(self.ler(rel).decode("utf-8"))

    @property
    def opcoes(self):
        r = dict(self.info["opcoes"])
        for e in self.extensoes:
            r.update(e.opcoes_no_conteudo())
        return r

    def opcoes_padrao(self):
        return {k: v["padrao"] for k, v in self.opcoes.items()}

    def validar_opcoes(self, opcoes):
        """Completa com os padrões e recusa opção ou valor desconhecido."""
        r = self.opcoes_padrao()
        for k, v in (opcoes or {}).items():
            if k not in self.opcoes or not _valor_aceito(self.opcoes[k], v):
                raise ErroMotor("opcao_invalida", f"Opção inválida: {k} = {v!r}.")
            r[k] = _na_ordem(self.opcoes[k], v)
        return r

    def opcoes_guardadas(self, opcoes):
        """Opções gravadas por outra versão: mantém as que ainda existem e descarta as demais."""
        r = self.opcoes_padrao()
        for k, v in (opcoes or {}).items():
            if k not in r:
                continue
            op = self.opcoes[k]
            novo = MIGRACOES.get(k, {}).get(v) if not isinstance(v, (list, dict)) and type(v) is not bool else None
            if novo is not None and not _valor_aceito(op, v) and _valor_aceito(op, novo):
                v = novo
            if op.get("formato") == "lista":
                if isinstance(v, bool):  # programa anterior: uma escolha só para todos
                    v = list(op["valores"]) if v else []
                elif isinstance(v, list):  # um item que saiu do conteúdo não derruba os outros
                    v = [x for x in op["valores"] if _na_lista(x, v)]
            if _valor_aceito(op, v):
                r[k] = _na_ordem(op, v)
        return r


# valores antigos que mudaram de nome: {opção: {antigo: novo}}
MIGRACOES = {"aneis": {1: 30}}  # personalizacao-visual: "1 anel" passou a ser escolher o de 30 m ou o de 35 m


def _na_lista(v, lista):
    return any(type(v) is type(x) and v == x for x in lista)


def _na_ordem(opcao, v):
    """Lista na ordem do conteúdo, para a mesma escolha ter sempre o mesmo valor."""
    if opcao.get("formato") == "trocas":  # skins do modo Avançado: só a forma; troca malformada sai
        import skins_avancadas as SKA
        return SKA.normalizar(v)
    return [x for x in opcao["valores"] if _na_lista(x, v)] if opcao.get("formato") == "lista" else v


def _valor_aceito(opcao, v):
    if opcao.get("formato") == "lista":
        return isinstance(v, list) and all(_na_lista(x, opcao["valores"]) for x in v) and len({str(x) for x in v}) == len(v)
    if opcao.get("formato") == "trocas":
        return isinstance(v, list)
    if opcao.get("formato") == "tela":
        return isinstance(v, str) and (v == "" or re.fullmatch(r"[1-9]\d{2,4}x[1-9]\d{2,4}", v) is not None)
    return _na_lista(v, opcao["valores"])


class Camada:
    """Um conjunto de entradas a acrescentar. assinatura identifica o conteúdo, para não regravar à toa."""

    def __init__(self, nome, assinatura, itens, shas, remover=()):
        self.nome = nome
        self.assinatura = assinatura
        self.itens = itens      # [(nome_bruto, tamanho, gravado, ler)]
        self.shas = shas        # {nome_minúsculo: sha1 do conteúdo}
        self.remover = sorted({r.lower() for r in remover})  # nomes que a camada tira da tabela
        self.tamanho = sum(i[2] for i in itens)


def camada_do_tema(conteudo, pacote, abertos, so=None):
    """Camada 'tema' de um pacote. abertos: lista onde fica o arquivo .dados, para quem usa fechar.
    so: só estas entradas (nomes em hexadecimal, como no índice)."""
    from camadas import nome_chave
    f = open(conteudo.caminho(f"tema/{pacote}.dados"), "rb")
    abertos.append(f)

    def leitor(offset, n):
        def ler():
            f.seek(offset)
            return f.read(n)
        return ler

    itens, shas = [], {}
    for e in conteudo.indice(pacote):
        if so is not None and e["nome_bruto"].hex() not in so:
            continue
        itens.append((e["nome_bruto"], e["tamanho"], e["gravado"], leitor(e["offset"], e["gravado"])))
        shas[nome_chave(e["nome_bruto"])] = e["sha1"]
    ass = hashlib.sha256((conteudo.sha(f"tema/{pacote}.idx") + conteudo.sha(f"tema/{pacote}.dados")).encode())
    if so is not None:
        ass.update("|".join(sorted(so)).encode())
    remover = remocoes_do_tema(conteudo, pacote) if so is None else []
    if remover:
        ass.update(conteudo.sha(f"tema/{pacote}.rem").encode())
    return Camada("tema", ass.hexdigest(), itens, shas, remover)


def remocoes_do_tema(conteudo, pacote):
    """Nomes (minúsculos) que a versão publicada não tem e o servidor tem; [] sem o arquivo .rem."""
    rel = f"tema/{pacote}.rem"
    if not conteudo.tem(rel):
        return []
    return json.loads(zlib.decompress(conteudo.ler(rel)))


def ler_do_tema(conteudo, pacote, nome):
    """Bytes de uma entrada da camada do tema (nome como no pacote, sem diferenciar maiúsculas)."""
    from camadas import nome_chave
    for e in conteudo.indice(pacote):
        if nome_chave(e["nome_bruto"]) == nome.lower():
            with open(conteudo.caminho(f"tema/{pacote}.dados"), "rb") as f:
                f.seek(e["offset"])
                d = f.read(e["gravado"])
            return d if e["gravado"] >= e["tamanho"] else zlib.decompress(d)
    raise KeyError(f"{nome} não está na camada do tema de {pacote}")


def camada_indexada(nome, conteudo, idx, dados, abertos):
    """Camada de um índice e um arquivo de dados quaisquer (mesmo formato do tema)."""
    from camadas import nome_chave
    f = open(conteudo.caminho(dados), "rb")
    abertos.append(f)

    def leitor(offset, n):
        def ler():
            f.seek(offset)
            return f.read(n)
        return ler

    itens, shas = [], {}
    for n, t, g, o, s in json.loads(zlib.decompress(conteudo.ler(idx))):
        bruto = bytes.fromhex(n)
        itens.append((bruto, t, g, leitor(o, g)))
        shas[nome_chave(bruto)] = s
    ass = hashlib.sha256((conteudo.sha(idx) + conteudo.sha(dados)).encode())
    return Camada(nome, ass.hexdigest(), itens, shas)


def camada_de_arquivos(nome, arquivos):
    """Camada com conteúdos prontos. arquivos: {nome_no_pacote: bytes}."""
    itens, shas = [], {}
    h = hashlib.sha256()
    for n in sorted(arquivos):
        dados = arquivos[n]
        comp = zlib.compress(dados, 9)
        if len(comp) >= len(dados):
            comp = bytes(dados)
        itens.append((n.encode("gbk"), len(dados), len(comp), lambda c=comp: c))
        shas[n.lower()] = hashlib.sha1(dados).hexdigest()
        h.update(n.lower().encode() + b"\0" + dados + b"\0")
    return Camada(nome, h.hexdigest(), itens, shas)
