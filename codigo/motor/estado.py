"""Estado por pasta de jogo e transação com diário.

Pasta do estado: <raiz>\\jogos\\<id>\\ com estado.json (o que está instalado), originais\\ (interfaces.pck e
config.ini de antes) e, durante uma operação, operacao.json + diario\\.

Transação: antes de mexer em um arquivo, guardar_*() anota no diário como devolvê-lo. confirmar() grava o estado novo
dentro do operacao.json (ponto de confirmação) e só depois o publica. Uma operação aberta encontrada na abertura é
revertida; uma confirmada é concluída.
"""
import hashlib
import json
import os
import shutil

from _base import ErroMotor
import camadas as C

FORMATO = 1


def raiz_padrao():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "YakuzaInterface")


def id_jogo(jogo):
    return hashlib.sha1(os.path.normcase(os.path.realpath(jogo)).encode("utf-8")).hexdigest()[:16]


def sha_arquivo(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                return h.hexdigest()
            h.update(b)


def gravar_json(path, dados):
    """Gravação atômica: ou o arquivo antigo, ou o novo inteiro."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def ler_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def gravar_arquivo(path, dados, mtime_ns=None):
    """Troca atômica do arquivo inteiro."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".yakuza_tmp"
    with open(tmp, "wb") as f:
        f.write(dados)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    if mtime_ns is not None:
        os.utime(path, ns=(mtime_ns, mtime_ns))


def remover_pasta_vazia(p):
    try:
        os.rmdir(p)
        return True
    except OSError:
        return False


def _copiar_trecho(fs, desde, destino):
    h = hashlib.sha256()
    with open(destino, "wb") as fd:
        fs.seek(desde)
        while True:
            b = fs.read(1 << 22)
            if not b:
                break
            h.update(b)
            fd.write(b)
        fd.flush()
        os.fsync(fd.fileno())
    return h.hexdigest()


class Estado:
    def __init__(self, jogo, raiz=None):
        self.jogo = os.path.realpath(jogo)
        self.pasta = os.path.join(raiz or raiz_padrao(), "jogos", id_jogo(jogo))
        self.arq = os.path.join(self.pasta, "estado.json")
        self.arq_op = os.path.join(self.pasta, "operacao.json")
        self.originais = os.path.join(self.pasta, "originais")
        self.diario = os.path.join(self.pasta, "diario")

    def ler(self):
        if not os.path.isfile(self.arq):
            return None
        d = ler_json(self.arq)
        if d.get("formato") != FORMATO:
            raise ErroMotor("estado_mais_novo", "Esta pasta foi configurada por uma versão mais nova do instalador. "
                                                "Use o instalador mais novo.")
        return d

    def operacao_pendente(self):
        return os.path.isfile(self.arq_op)

    def pacotes_da_operacao(self):
        """Pacotes existentes que a operação interrompida ainda tem de devolver."""
        if not self.operacao_pendente():
            return []
        op = ler_json(self.arq_op)
        if op.get("fase") == "confirmada":
            return []
        return [os.path.basename(i["caminho"]) for i in op["itens"]
                if i["caminho"].lower().endswith(".pck") and os.path.isfile(i["caminho"])]

    def recuperar(self):
        """Trata uma operação interrompida. Devolve (None | 'revertida' | 'concluida', avisos)."""
        if not self.operacao_pendente():
            self._limpar_diario()
            return None, []
        op = ler_json(self.arq_op)
        if op.get("fase") == "confirmada":
            self._publicar(op)
            return "concluida", []
        avisos = []
        for item in reversed(op["itens"]):
            a = _devolver(item, self.diario)
            if a:
                avisos.append(a)
        self._encerrar()
        return "revertida", avisos

    def _publicar(self, op):
        if op["novo_estado"] is None:
            if os.path.isfile(self.arq):
                os.remove(self.arq)
        else:
            gravar_json(self.arq, op["novo_estado"])
        for nome in op.get("apagar_originais", []):
            p = os.path.join(self.originais, nome)
            if os.path.isfile(p):
                os.remove(p)
        self._encerrar()

    def _encerrar(self):
        if os.path.isfile(self.arq_op):
            os.remove(self.arq_op)
        self._limpar_diario()

    def _limpar_diario(self):
        if os.path.isdir(self.diario):
            shutil.rmtree(self.diario, ignore_errors=True)


def _devolver(item, diario):
    """Devolve um arquivo ao estado anotado no diário. Idempotente. Devolve um aviso se o arquivo for de outro."""
    p = item["caminho"]
    if item["tipo"] == "pasta":  # criada pela operação: sai se estiver vazia
        remover_pasta_vazia(p)
        return None
    nome = os.path.basename(p)
    tmp = p + ".yakuza_tmp"
    if os.path.isfile(tmp):
        os.remove(tmp)
    if item["tipo"] == "inteiro":
        atual = sha_arquivo(p) if os.path.isfile(p) else None
        if atual == item["sha"]:
            if atual is not None:
                os.utime(p, ns=(item["mtime_ns"], item["mtime_ns"]))
            return None
        if atual is not None and atual not in item["depois"]:
            return f"{nome}: trocado por outro programa durante a operação; não foi alterado"
        if item["sha"] is None:
            os.remove(p)
            return None
        with open(os.path.join(diario, item["copia"]), "rb") as f:
            gravar_arquivo(p, f.read(), item["mtime_ns"])
        return None
    # cauda: o arquivo até 'desde' não é alterado por nenhuma operação (fora o tamanho no cabeçalho)
    if not os.path.isfile(p):
        return f"{nome}: não existe mais; nada a devolver"
    desde, tamanho = item["desde"], item["tamanho"]
    with open(p, "r+b") as f:
        f.seek(0, 2)
        if f.tell() < desde or C.marca(f, desde) != item["marca"]:
            return f"{nome}: trocado por outro programa durante a operação; não foi alterado"
        f.truncate(desde)
        if item["copia"]:
            f.seek(desde)
            h = hashlib.sha256()
            with open(os.path.join(diario, item["copia"]), "rb") as fo:
                while True:
                    b = fo.read(1 << 22)
                    if not b:
                        break
                    h.update(b)
                    f.write(b)
            if h.hexdigest() != item["sha_cauda"]:
                raise ErroMotor("diario_corrompido", f"A cópia de segurança de {nome} está corrompida. "
                                                     "Repare os arquivos pelo launcher.")
        f.seek(0)
        f.write(bytes.fromhex(item["cabecalho"]))
        f.flush()
        os.fsync(f.fileno())
        f.seek(0, 2)
        if f.tell() != tamanho:
            raise ErroMotor("recuperacao_falhou", f"Não consegui devolver {nome}. Repare os arquivos pelo launcher.")
    os.utime(p, ns=(item["mtime_ns"], item["mtime_ns"]))
    return None


class Transacao:
    def __init__(self, estado, descricao):
        self.e = estado
        os.makedirs(estado.pasta, exist_ok=True)
        if estado.operacao_pendente():
            raise ErroMotor("operacao_pendente", "Há uma operação interrompida a recuperar.")
        shutil.rmtree(estado.diario, ignore_errors=True)
        os.makedirs(estado.diario, exist_ok=True)
        os.makedirs(estado.originais, exist_ok=True)
        self.op = {"formato": FORMATO, "fase": "aberta", "descricao": descricao, "itens": []}
        self._gravar()

    def _gravar(self):
        gravar_json(self.e.arq_op, self.op)

    def guardar_inteiro(self, path, depois):
        """Anota o arquivo inteiro. depois: sha256 do que a operação vai gravar (None = vai apagar)."""
        item = {"tipo": "inteiro", "caminho": path, "sha": None, "depois": [depois] if depois else []}
        if os.path.isfile(path):
            copia = f"{len(self.op['itens']):02d}_{os.path.basename(path)}"
            item.update(mtime_ns=os.stat(path).st_mtime_ns, copia=copia)
            with open(path, "rb") as f:
                item["sha"] = _copiar_trecho(f, 0, os.path.join(self.e.diario, copia))
        self.op["itens"].append(item)
        self._gravar()

    def criar_pastas(self, pasta, limite):
        """Cria a pasta (dentro de limite), anotando as que não existiam. Devolve as criadas, da mais externa para dentro."""
        faltam = []
        p = pasta
        while not os.path.isdir(p) and os.path.normcase(p) != os.path.normcase(limite):
            faltam.insert(0, p)
            p = os.path.dirname(p)
        for p in faltam:
            self.op["itens"].append({"tipo": "pasta", "caminho": p})
        if faltam:
            self._gravar()
            os.makedirs(pasta, exist_ok=True)
        return faltam

    def guardar_cauda(self, path, desde):
        """Anota o .pck que será truncado em 'desde' (ou só acrescentado, se desde == tamanho)."""
        tamanho = os.path.getsize(path)
        item = {"tipo": "cauda", "caminho": path, "desde": desde, "tamanho": tamanho,
                "mtime_ns": os.stat(path).st_mtime_ns, "copia": None, "sha_cauda": None}
        with open(path, "rb") as f:
            item["cabecalho"] = f.read(12).hex()
            item["marca"] = C.marca(f, desde)
            if desde < tamanho:
                item["copia"] = f"{len(self.op['itens']):02d}_{os.path.basename(path)}.cauda"
                item["sha_cauda"] = _copiar_trecho(f, desde, os.path.join(self.e.diario, item["copia"]))
        self.op["itens"].append(item)
        self._gravar()

    def confirmar(self, novo_estado, apagar_originais=()):
        self.op.update(fase="confirmada", novo_estado=novo_estado, apagar_originais=list(apagar_originais))
        self._gravar()
        self.e._publicar(self.op)

    def reverter(self):
        return self.e.recuperar()[1]
