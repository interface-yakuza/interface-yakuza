"""Extensões do instalador (.yakext): arquivos só de dados, assinados, que acrescentam recursos ao plano.

Formato (um .zip):
    extensao.json   manifesto: formato, id, nome, versao, interfaces, opcoes, operacoes, arquivos {nome: {tamanho, sha256}}
    assinatura.bin  Ed25519 (64 bytes) sobre os bytes exatos do extensao.json
    <dados>         só os arquivos listados em "arquivos"

Operações (as únicas; outra exige formato novo e um instalador novo):
    camada          {"op": "camada", "pacote": "shaders.pck", "indice": arq, "dados": arq}
                    índice e dados no mesmo formato das camadas do conteúdo (JSON comprimido + entradas comprimidas)
    campos_por_item {"op": "campos_por_item", "texto": "...", "itens": [{id, nome, id_antes_do_nome,
                    campo_depois_do_nome, antes, depois}]} no data\\elements.data; campos de texto de 128 bytes (GBK)
    solto           {"op": "solto", "destino": "pasta\\arquivo", "arquivo": arq}
Cada operação pode ter "se": {opção: valor}; só vale quando todas as opções da extensão têm o valor dado.

Formato 2, ainda só de dados:
    abas            [{"id": "bau", "titulo": "Baú"}] (até 2); cada opção diz a "aba": interface, efeitos, skins ou uma
                    aba declarada (sem "aba": efeitos)
    nomes           por opção: {valor como texto: nome na tela} (até 40 letras)
    previas         por opção: {valor como texto: arquivo PNG/JPEG listado em "arquivos"} (até 2 MB e 2048 px; 32 no total)
    "se"            além do valor simples (igual a): {"um_de": [valores]} ou {"diferente_de": valor}
Um manifesto do formato 1 com qualquer recurso do formato 2 é recusado. Valor como texto: true/false, o número, o texto.

Nada vindo da extensão é executado. A assinatura é conferida a cada leitura (na importação e antes de cada aplicação).
"""
import hashlib
import io
import json
import os
import re
import shutil
import stat
import zipfile
import zlib

from _base import ErroMotor, descomprimir_limitado, nome_reservado
import camadas as C
import conteudo as CT
import ed25519 as ED
import estado as E

FORMATO = 2                     # formato mais novo de .yakext que este motor entende
SUFIXO = ".yakext"
MANIFESTO = "extensao.json"
ASSINATURA = "assinatura.bin"
LIMITE_TOTAL = 64 * 2**20       # soma dos dados descomprimidos
LIMITE_ARQUIVO = 48 * 2**20
LIMITE_MANIFESTO = 4 * 2**20
MAX_ARQUIVOS = 64
OPERACOES = ("camada", "campos_por_item", "solto")
PACOTES_CAMADA = ("surfaces.pck", "gfx.pck", "shaders.pck", "models.pck", "trees.pck", "configs.pck")
ELEMENTS = "data\\elements.data"
CAMPO = 128
PROIBIDOS = (".py", ".pyc", ".pyd", ".pyw", ".dll", ".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".scr",
             ".com", ".lnk", ".jar", ".sys", ".cpl", ".hta", ".reg")
RE_ID = re.compile(r"[a-z][a-z0-9_]{1,31}")
RE_VERSAO = re.compile(r"\d{1,4}(\.\d{1,4}){0,3}")
RE_NOME_DADO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}")
# arquivos soltos de uma extensão: só formatos de dados do jogo (lista de permitidos, revisão de segurança v1.2.0)
PERMITIDOS_SOLTO = (".gfx", ".tga", ".dds", ".bmp", ".png", ".jpg", ".jpeg", ".ecm", ".smd", ".ski", ".bon", ".stck",
                    ".att", ".sdr", ".txt", ".wav", ".ogg", ".mp3", ".fx", ".mox", ".umd", ".chf", ".spt", ".bin")
CHAVE_PUBLICA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chave_extensoes.pub")
ALTERADA = "extensão alterada ou de outra origem"
ABAS_INSTALADOR = ("interface", "efeitos", "skins")
MAX_ABAS, MAX_TITULO, MAX_NOME_VALOR = 2, 24, 40
MAX_PREVIAS, LIMITE_PREVIA, LADO_PREVIA = 32, 2 * 2**20, 2048


def texto_valor(v):
    """Valor de opção como chave de 'nomes' e 'previas'."""
    return ("true" if v else "false") if isinstance(v, bool) else str(v)


class ErroExtensao(ErroMotor):
    pass


def recusar(msg, codigo="extensao_recusada"):
    raise ErroExtensao(codigo, f"Extensão recusada: {msg}. Nada foi copiado.")


def pasta_padrao(raiz=None):
    return os.path.join(raiz or E.raiz_padrao(), "extensoes")


def ler_chave_publica(caminho=None):
    with open(caminho or CHAVE_PUBLICA, encoding="ascii") as f:
        chave = bytes.fromhex(f.read().split("#")[0].strip())
    if len(chave) != 32:
        raise ErroExtensao("falha", "A chave pública das extensões está corrompida. Instale de novo.")
    return chave


def versao_tupla(v):
    return tuple(int(x) for x in v.split("."))


def destino_seguro(d):
    """Caminho relativo à pasta do jogo, com '\\', sem '..', sem unidade, sem começar em barra. None se inseguro."""
    if not isinstance(d, str) or not d or len(d) > 200:
        return None
    d = d.replace("/", "\\")
    if d.startswith("\\") or ":" in d or any(c in d for c in '<>"|?*\0') or any(ord(c) < 32 for c in d):
        return None
    partes = d.split("\\")
    if any(p in ("", ".", "..") or p != p.strip() or p.endswith(".") or nome_reservado(p) for p in partes):
        return None
    if os.path.splitext(d)[1].lower() not in PERMITIDOS_SOLTO:
        return None
    return d


class Extensao:
    def __init__(self, manifesto, dados, bruto, assinatura):
        self.m = manifesto
        self.dados = dados              # {nome: bytes}
        self.bruto = bruto              # bytes do arquivo .yakext inteiro
        self.assinatura = assinatura
        self.id = manifesto["id"]
        self.nome = manifesto["nome"]
        self.versao = manifesto["versao"]
        self.interfaces = list(manifesto["interfaces"])
        self.opcoes = manifesto.get("opcoes", {})
        self.operacoes = manifesto["operacoes"]
        self.abas = manifesto.get("abas", [])
        self.previas = {}               # {opção: {valor como texto: caminho extraído}} (carregar)

    def chave(self, opcao):
        return f"{self.id}.{opcao}"

    def opcoes_no_conteudo(self):
        r = {}
        for k, v in self.opcoes.items():
            d = dict(v, extensao=self.id)
            if k in self.previas:
                d["previas"] = dict(self.previas[k])
            else:
                d.pop("previas", None)
            r[self.chave(k)] = d
        return r

    def compativel(self, versao_interface):
        return versao_interface in self.interfaces

    def descrever(self):
        return {"id": self.id, "nome": self.nome, "versao": self.versao, "interfaces": self.interfaces,
                "opcoes": list(self.opcoes_no_conteudo()), "abas": [dict(a) for a in self.abas]}

    def extrair_previas(self, pasta):
        """Grava as prévias (já conferidas pela assinatura) em pasta e guarda o caminho de cada uma."""
        self.previas = {}
        for k, v in self.opcoes.items():
            for valor, arq in (v.get("previas") or {}).items():
                destino = os.path.join(pasta, arq)
                if not os.path.isfile(destino) or os.path.getsize(destino) != len(self.dados[arq]):
                    os.makedirs(pasta, exist_ok=True)
                    E.gravar_arquivo(destino, self.dados[arq])
                self.previas.setdefault(k, {})[valor] = destino

    def _vale(self, op, opcoes):
        return all(condicao(opcoes.get(self.chave(k)), c) for k, c in (op.get("se") or {}).items())

    def contribuir(self, plano, opcoes):
        """Acrescenta ao plano as operações valendo para as opções (já com as chaves '<id>.<opção>')."""
        for i, op in enumerate(self.operacoes):
            if not self._vale(op, opcoes):
                continue
            if op["op"] == "camada":
                plano.camadas.setdefault(op["pacote"], []).append(self._camada(op, i))
            elif op["op"] == "campos_por_item":
                itens = op["itens"]
                plano.campos.setdefault(ELEMENTS, []).append(
                    (op.get("texto") or self.nome, lambda dados, itens=itens: faixas_por_item(dados, itens)))
            else:
                d = self.dados[op["arquivo"]]
                plano.soltos[destino_seguro(op["destino"])] = (lambda d=d: d, hashlib.sha256(d).hexdigest())

    def _camada(self, op, i):
        idx, dados = self.dados[op["indice"]], self.dados[op["dados"]]
        itens, shas = [], {}
        for n, t, g, o, s in json.loads(_indice(idx)):
            bruto = bytes.fromhex(n)
            itens.append((bruto, t, g, lambda o=o, g=g: dados[o:o + g]))
            shas[C.nome_chave(bruto)] = s
        ass = hashlib.sha256((self.m["arquivos"][op["indice"]]["sha256"] + self.m["arquivos"][op["dados"]]["sha256"])
                             .encode()).hexdigest()
        return CT.Camada(f"ext-{self.id}" + (f"-{i}" if i else ""), ass, itens, shas)


# ------------------------------------------------------------------ campos por item no elements.data

class Incompativel(Exception):
    pass


def _campo(valor):
    b = valor.encode("gbk")
    if len(b) >= CAMPO:
        raise Incompativel(f"caminho longo demais: {valor}")
    return b + b"\0" * (CAMPO - len(b))


def _norm(c):
    return c.replace("/", "\\").strip().lower()


def faixas_por_item(dados, itens):
    """[(posição, 128 bytes)] para cada item, achado pelo nome (UTF-16) e pelo id antes dele. Incompativel se o item
    não estiver como esperado (nem com o valor antigo, nem com o novo)."""
    import dados_jogo as D
    dados = bytes(dados)
    r = []
    for it in itens:
        alvo = it["nome"].encode("utf-16le") + b"\0\0"
        achados = []
        p = dados.find(alvo)
        while p >= 0:
            q = p - it["id_antes_do_nome"]
            if p % 2 == 0 and q >= 0 and int.from_bytes(dados[q:q + 4], "little") == it["id"]:
                achados.append(p)
            p = dados.find(alvo, p + 1)
        if len(achados) != 1:
            raise D.Incompativel(f"o item {it['id']} não está como esperado no jogo")
        off = achados[0] + it["campo_depois_do_nome"]
        if off + CAMPO > len(dados):
            raise D.Incompativel(f"o item {it['id']} não está como esperado no jogo")
        atual = dados[off:off + CAMPO].split(b"\0")[0].decode("gbk", "replace")
        if _norm(atual) not in (_norm(it["antes"]), _norm(it["depois"])):
            raise D.Incompativel(f"o item {it['id']} já tem outro valor no jogo")
        try:
            novo = _campo(it["depois"])
        except Incompativel as ex:
            raise D.Incompativel(str(ex))
        if dados[off:off + CAMPO] != novo:
            r.append((off, novo))
    return r


# ------------------------------------------------------------------ leitura e validação

def mesmo_valor(a, b):
    return type(a) is type(b) and a == b


def condicao(valor, c):
    """Condição 'se' de uma operação: valor simples (igual a), {"um_de": [...]} ou {"diferente_de": v}."""
    if isinstance(c, dict):
        if "um_de" in c:
            return any(mesmo_valor(valor, x) for x in c["um_de"])
        return not mesmo_valor(valor, c["diferente_de"])
    return mesmo_valor(valor, c)


def _validar_abas(m):
    abas = m.get("abas")
    if abas is None:
        return []
    if m["formato"] < 2:
        recusar("abas próprias exigem o formato 2")
    if not isinstance(abas, list) or len(abas) > MAX_ABAS:
        recusar(f"abas inválidas (até {MAX_ABAS})")
    ids = []
    for a in abas:
        if not isinstance(a, dict) or set(a) != {"id", "titulo"} or not isinstance(a["id"], str) \
                or not RE_ID.fullmatch(a["id"]) or a["id"] in ABAS_INSTALADOR or a["id"] in ids:
            recusar(f"aba inválida: {a!r}")
        t = a["titulo"]
        if not isinstance(t, str) or not 1 <= len(t.strip()) <= MAX_TITULO or not t.isprintable():
            recusar(f"título de aba inválido (1 a {MAX_TITULO} letras): {str(t)[:40]!r}")
        ids.append(a["id"])
    return ids


def _validar_opcoes(opcoes, formato=1, abas=(), arquivos=()):
    if not isinstance(opcoes, dict) or len(opcoes) > 16:
        recusar("opções inválidas no manifesto")
    previas = 0
    for k, v in opcoes.items():
        if not RE_ID.fullmatch(k) or not isinstance(v, dict):
            recusar(f"opção inválida: {k!r}")
        vals = v.get("valores")
        if not isinstance(vals, list) or not 2 <= len(vals) <= 16 or v.get("padrao") not in vals \
                or not all(isinstance(x, (bool, int, str)) for x in vals) or not isinstance(v.get("texto"), str):
            recusar(f"opção {k}: valores, padrão ou texto inválidos")
        if len({texto_valor(x) for x in vals}) != len(vals):
            recusar(f"opção {k}: valores repetidos")
        if "formato" in v:
            recusar(f"opção {k}: formato de opção não aceito em extensões")
        if "aba" in v and v["aba"] not in ABAS_INSTALADOR and v["aba"] not in abas:
            recusar(f"opção {k}: aba que a extensão não declarou: {v['aba']!r}")
        if "descricao" in v and (not isinstance(v["descricao"], str) or len(v["descricao"]) > 300):
            recusar(f"opção {k}: descrição inválida")
        textos = {texto_valor(x) for x in vals}
        for campo in ("nomes", "previas"):
            if campo not in v:
                continue
            if formato < 2:
                recusar(f"opção {k}: '{campo}' exige o formato 2")
            d = v[campo]
            if not isinstance(d, dict) or any(c not in textos for c in d):
                recusar(f"opção {k}: '{campo}' cita um valor que a opção não tem")
            for c, x in d.items():
                if campo == "nomes" and (not isinstance(x, str) or not 1 <= len(x.strip()) <= MAX_NOME_VALOR
                                         or not x.isprintable()):
                    recusar(f"opção {k}: nome do valor {c!r} inválido (1 a {MAX_NOME_VALOR} letras)")
                if campo == "previas" and x not in arquivos:
                    recusar(f"opção {k}: a prévia de {c!r} cita um arquivo que não está na extensão: {x!r}")
            if campo == "previas":
                previas += len(d)
    if previas > MAX_PREVIAS:
        recusar(f"prévias demais (até {MAX_PREVIAS})")


def tamanho_imagem(d):
    """(largura, altura) de um PNG ou JPEG pelo cabeçalho; None se não for nenhum dos dois."""
    if d[:8] == b"\x89PNG\r\n\x1a\n" and len(d) >= 24 and d[12:16] == b"IHDR":
        return int.from_bytes(d[16:20], "big"), int.from_bytes(d[20:24], "big")
    if d[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(d):
            if d[i] != 0xFF:
                return None
            marca = d[i + 1]
            if marca in (0xD8, 0x01) or 0xD0 <= marca <= 0xD7:
                i += 2
                continue
            n = int.from_bytes(d[i + 2:i + 4], "big")
            if marca in (0xC0, 0xC1, 0xC2):
                return int.from_bytes(d[i + 7:i + 9], "big"), int.from_bytes(d[i + 5:i + 7], "big")
            if marca == 0xDA or n < 2:
                return None
            i += 2 + n
    return None


def _validar_previas(m, dados):
    for k, v in m.get("opcoes", {}).items():
        for c, arq in (v.get("previas") or {}).items():
            d = dados[arq]
            t = tamanho_imagem(d)
            if len(d) > LIMITE_PREVIA or t is None or not (0 < t[0] <= LADO_PREVIA and 0 < t[1] <= LADO_PREVIA):
                recusar(f"a prévia {arq} não é uma imagem PNG ou JPEG de até {LIMITE_PREVIA // 2**20} MB e "
                        f"{LADO_PREVIA} px de lado")


def _validar_item(it):
    ok = (isinstance(it, dict) and type(it.get("id")) is int and it["id"] > 0 and isinstance(it.get("nome"), str)
          and it["nome"] and all(type(it.get(k)) is int and 0 <= it[k] < 4096
                                 for k in ("id_antes_do_nome", "campo_depois_do_nome"))
          and isinstance(it.get("antes"), str) and isinstance(it.get("depois"), str) and it["depois"])
    if not ok:
        recusar("item inválido em campos_por_item")
    try:
        _campo(it["depois"])
    except (Incompativel, UnicodeEncodeError):
        recusar(f"valor longo demais ou inválido no item {it.get('id')}")


def _validar_operacoes(m, dados):
    ops = m.get("operacoes")
    if not isinstance(ops, list) or not ops or len(ops) > 32:
        recusar("lista de operações inválida")
    destinos = set()
    for op in ops:
        if not isinstance(op, dict) or op.get("op") not in OPERACOES:
            nome = op.get("op") if isinstance(op, dict) else op
            raise ErroExtensao("instalador_velho", f"Extensão recusada: a operação {nome!r} não é conhecida por este "
                                                   "instalador. Baixe o instalador mais novo. Nada foi copiado.")
        se = op.get("se", {})
        if not isinstance(se, dict) or any(not _condicao_valida(m, k, c) for k, c in se.items()):
            recusar(f"condição 'se' inválida na operação {op['op']}")
        if op["op"] == "camada":
            if op.get("pacote") not in PACOTES_CAMADA:
                recusar(f"pacote não aceito: {op.get('pacote')!r}")
            for k in ("indice", "dados"):
                if op.get(k) not in dados:
                    recusar(f"a camada cita um arquivo que não está na extensão: {op.get(k)!r}")
            try:
                idx = json.loads(_indice(dados[op["indice"]]))
                tam = len(dados[op["dados"]])
                for n, t, g, o, s in idx:
                    nome = bytes.fromhex(n).decode("gbk").replace("/", "\\")
                    if not nome or nome.startswith("\\") or ":" in nome or ".." in nome.split("\\"):
                        raise ValueError(nome)
                    if not (0 <= o and 0 < g and o + g <= tam and t >= 0 and len(s) == 40):
                        raise ValueError(n)
            except (ValueError, TypeError, zlib.error, UnicodeDecodeError):
                recusar("índice da camada inválido")
        elif op["op"] == "campos_por_item":
            if not isinstance(op.get("itens"), list) or not op["itens"] or len(op["itens"]) > 256:
                recusar("campos_por_item sem itens")
            for it in op["itens"]:
                _validar_item(it)
        else:
            d = destino_seguro(op.get("destino"))
            if d is None:
                recusar(f"caminho fora da pasta do jogo ou não aceito: {op.get('destino')!r}")
            if d.lower() in destinos:
                recusar(f"destino repetido: {d}")
            destinos.add(d.lower())
            if op.get("arquivo") not in dados:
                recusar(f"o arquivo solto cita um arquivo que não está na extensão: {op.get('arquivo')!r}")


def _condicao_valida(m, k, c):
    if k not in m.get("opcoes", {}):
        return False
    vals = m["opcoes"][k]["valores"]
    no = lambda x: isinstance(x, (bool, int, str)) and any(mesmo_valor(x, y) for y in vals)  # noqa: E731
    if not isinstance(c, dict):
        return no(c)
    if m["formato"] < 2 or len(c) != 1:
        return False
    if "um_de" in c:
        return isinstance(c["um_de"], list) and c["um_de"] and all(no(x) for x in c["um_de"])
    if "diferente_de" in c:
        return no(c["diferente_de"])
    return False


def _validar_manifesto(m):
    if not isinstance(m, dict):
        recusar("manifesto inválido")
    f = m.get("formato")
    if type(f) is not int or f < 1:
        recusar("formato inválido")
    if f > FORMATO:
        raise ErroExtensao("instalador_velho", f"Extensão recusada: ela exige o formato {f} e este instalador conhece "
                                               f"até o {FORMATO}. Baixe o instalador mais novo. Nada foi copiado.")
    if not isinstance(m.get("id"), str) or not RE_ID.fullmatch(m["id"]) or nome_reservado(m["id"]):
        recusar("id inválido")
    if not isinstance(m.get("nome"), str) or not 1 <= len(m["nome"]) <= 60:
        recusar("nome inválido")
    if not isinstance(m.get("versao"), str) or not RE_VERSAO.fullmatch(m["versao"]):
        recusar("versão inválida")
    if not isinstance(m.get("interfaces"), list) or not m["interfaces"] \
            or not all(isinstance(x, str) and len(x) < 40 for x in m["interfaces"]):
        recusar("lista de versões da interface inválida")
    if not isinstance(m.get("arquivos"), dict) or len(m["arquivos"]) > MAX_ARQUIVOS:
        recusar("lista de arquivos inválida")
    for n, a in m["arquivos"].items():
        if not RE_NOME_DADO.fullmatch(n) or nome_reservado(n) or n in (MANIFESTO, ASSINATURA) \
                or os.path.splitext(n)[1].lower() in PROIBIDOS:
            recusar(f"arquivo de dados não aceito: {n!r}")
        if not isinstance(a, dict) or type(a.get("tamanho")) is not int or not isinstance(a.get("sha256"), str):
            recusar(f"arquivo {n}: tamanho ou sha256 ausente")
    if sum(a["tamanho"] for a in m["arquivos"].values()) > LIMITE_TOTAL:
        recusar("grande demais")
    abas = _validar_abas(m)
    _validar_opcoes(m.get("opcoes", {}), m["formato"], abas, m["arquivos"])


def _indice(dados):
    """Índice de uma camada (JSON comprimido), com teto de tamanho."""
    r = descomprimir_limitado(dados, LIMITE_MANIFESTO)
    if r is None:
        raise ValueError("índice grande demais ou corrompido")
    return r


def entradas_declaradas(bruto):
    """(entradas, tamanho do diretório central) pelo registro final do zip, sem abrir o zip; None se não achar ou
    se for zip64 (as extensões nunca são). Lido antes de qualquer outra coisa (revisão de segurança v1.2.0)."""
    i = bruto.rfind(b"PK\x05\x06", max(0, len(bruto) - 65557))
    if i < 0 or len(bruto) - i < 22:
        return None
    total = int.from_bytes(bruto[i + 10:i + 12], "little")
    tamanho = int.from_bytes(bruto[i + 12:i + 16], "little")
    if total == 0xFFFF or tamanho == 0xFFFFFFFF:
        return None
    return total, tamanho


def ler_bytes(bruto, chave=None):
    """Extensao a partir dos bytes do .yakext. ErroExtensao com o motivo se algo não estiver certo."""
    if len(bruto) > LIMITE_TOTAL + LIMITE_MANIFESTO + 2**20:
        recusar("arquivo grande demais")
    declarado = entradas_declaradas(bruto)
    if declarado is None:
        recusar("o arquivo não é uma extensão")
    if declarado[0] > MAX_ARQUIVOS + 2 or declarado[1] > (MAX_ARQUIVOS + 2) * 400:
        recusar("arquivos demais")
    try:
        z = zipfile.ZipFile(io.BytesIO(bruto))
        infos = z.infolist()
    except (zipfile.BadZipFile, ValueError, OSError):
        recusar("o arquivo não é uma extensão")
    if len(infos) > MAX_ARQUIVOS + 2:
        recusar("arquivos demais")
    nomes = {}
    for i in infos:
        n = i.filename
        if i.is_dir() or "/" in n or "\\" in n or ":" in n or n.startswith(".") or n in nomes:
            recusar(f"caminho não aceito dentro da extensão: {n!r}")
        if stat.S_ISLNK(i.external_attr >> 16):
            recusar(f"link dentro da extensão: {n!r}")
        if i.flag_bits & 0x1:
            recusar("arquivo cifrado dentro da extensão")
        if i.file_size > max(LIMITE_ARQUIVO, LIMITE_MANIFESTO):
            recusar(f"{n} é grande demais")
        nomes[n] = i
    if MANIFESTO not in nomes or ASSINATURA not in nomes:
        recusar("falta o manifesto ou a assinatura")

    def ler(n, limite):
        with z.open(nomes[n]) as f:
            d = f.read(limite + 1)
        if len(d) > limite:
            recusar(f"{n} é grande demais")
        return d

    try:
        bruto_m = ler(MANIFESTO, LIMITE_MANIFESTO)
        assinatura = ler(ASSINATURA, 64)
        if not ED.verificar(chave if chave is not None else ler_chave_publica(), bruto_m, assinatura):
            raise ErroExtensao("extensao_alterada", f"Extensão recusada: {ALTERADA}. Nada foi copiado.")
        try:
            m = json.loads(bruto_m.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            recusar("manifesto ilegível")
        _validar_manifesto(m)
        extras = set(nomes) - {MANIFESTO, ASSINATURA} - set(m["arquivos"])
        if extras:
            recusar(f"arquivo não listado no manifesto: {sorted(extras)[0]!r}")
        dados = {}
        for n, a in m["arquivos"].items():
            if n not in nomes:
                recusar(f"falta o arquivo {n}")
            d = ler(n, LIMITE_ARQUIVO)
            if len(d) != a["tamanho"] or hashlib.sha256(d).hexdigest() != a["sha256"]:
                raise ErroExtensao("extensao_alterada", f"Extensão recusada: {ALTERADA}. Nada foi copiado.")
            dados[n] = d
    except (zipfile.BadZipFile, zlib.error, OSError, EOFError, NotImplementedError):
        recusar("o arquivo está corrompido")
    _validar_operacoes(m, dados)
    _validar_previas(m, dados)
    ext = Extensao(m, dados, bruto, assinatura)
    ext.revogacao = hashlib.sha256(bruto_m).hexdigest()  # identificador usado na lista de revogadas
    return ext


def ler(caminho, chave=None):
    try:
        with open(caminho, "rb") as f:
            bruto = f.read(LIMITE_TOTAL + LIMITE_MANIFESTO + 2**20 + 1)
    except OSError:
        raise ErroExtensao("extensao_recusada", f"Não foi possível ler {caminho}.")
    return ler_bytes(bruto, chave)


# ------------------------------------------------------------------ pasta de extensões importadas

REVOGADAS = "revogadas_assinadas.json"  # só revogações de avisos assinados (o revogadas.json antigo não é lido)
REVOGADA = "revogada pelo autor"
RE_REVOGACAO = re.compile(r"[0-9a-f]{64}")


def revogadas(pasta):
    """Identificadores (SHA-256 do manifesto) das extensões revogadas, guardados pelo Configurador. Só cresce."""
    try:
        with open(os.path.join(pasta, REVOGADAS), encoding="utf-8") as f:
            lista = json.load(f)
    except (OSError, ValueError):
        return set()
    return {x for x in lista[:4096] if isinstance(x, str) and RE_REVOGACAO.fullmatch(x)} if isinstance(lista, list) else set()


def carregar(pasta, versao_interface, chave=None):
    """(ativas, avisos, situacao) das extensões importadas. Alterada ou incompatível fica de fora, com aviso.
    situacao: [{id, nome, versao, situacao: ativa|incompativel|alterada, mensagem}]."""
    ativas, avisos, situacao = [], [], []
    if not os.path.isdir(pasta):
        return ativas, avisos, situacao
    rev = revogadas(pasta)
    for n in sorted(os.listdir(pasta)):
        if not n.endswith(SUFIXO):
            continue
        p = os.path.join(pasta, n)
        try:
            ext = ler(p, chave)
        except ErroExtensao as ex:
            msg = f"A extensão {n[:-len(SUFIXO)]} foi ignorada ({ALTERADA if ex.codigo == 'extensao_alterada' else ex.mensagem})."
            avisos.append(msg)
            situacao.append({"id": n[:-len(SUFIXO)], "nome": n[:-len(SUFIXO)], "versao": None, "situacao": "alterada",
                             "mensagem": msg})
            continue
        if ext.id + SUFIXO != n:
            msg = f"A extensão {n} foi ignorada (nome de arquivo diferente do id)."
            avisos.append(msg)
            situacao.append({"id": n[:-len(SUFIXO)], "nome": ext.nome, "versao": ext.versao, "situacao": "alterada",
                             "mensagem": msg})
            continue
        if ext.revogacao in rev:
            msg = f"A extensão {ext.nome} {ext.versao} foi desligada: {REVOGADA}. Remova-a ou importe uma versão nova."
            avisos.append(msg)
            situacao.append({**ext.descrever(), "situacao": "revogada", "mensagem": msg})
            continue
        if not ext.compativel(versao_interface):
            msg = (f"A extensão {ext.nome} {ext.versao} não é compatível com a interface {versao_interface} e ficou "
                   "desligada até chegar uma versão compatível.")
            avisos.append(msg)
            situacao.append({**ext.descrever(), "situacao": "incompativel", "mensagem": msg})
            continue
        try:
            ext.extrair_previas(os.path.join(pasta, "previas", ext.id, ext.versao))
        except OSError:
            ext.previas = {}  # sem as imagens, a opção aparece sem prévia
        ativas.append(ext)
        situacao.append({**ext.descrever(), "situacao": "ativa", "mensagem": ""})
    _limpar_previas(pasta, {e.id: e.versao for e in ativas})
    return ativas, avisos, situacao


def _limpar_previas(pasta, ativas):
    """Apaga as prévias de extensões removidas ou de outras versões."""
    raiz = os.path.join(pasta, "previas")
    if not os.path.isdir(raiz):
        return
    for id_ in os.listdir(raiz):
        p = os.path.join(raiz, id_)
        for v in (os.listdir(p) if os.path.isdir(p) else []):
            if ativas.get(id_) != v:
                shutil.rmtree(os.path.join(p, v), ignore_errors=True)
        if os.path.isdir(p) and not os.listdir(p):
            shutil.rmtree(p, ignore_errors=True)


def importar(pasta, arquivo, aceitar=False, chave=None):
    """Confere e copia o .yakext para a pasta. Mais nova (ou igual) troca a importada; mais velha pede --aceitar."""
    ext = ler(arquivo, chave)
    if ext.revogacao in revogadas(pasta):
        raise ErroExtensao("extensao_recusada", f"A extensão {ext.nome} {ext.versao} foi {REVOGADA} e não pode ser "
                                                "importada. Nada foi copiado.")
    destino = os.path.join(pasta, ext.id + SUFIXO)
    anterior = None
    if os.path.isfile(destino):
        try:
            anterior = ler(destino, chave)
        except ErroExtensao:
            anterior = None  # a guardada está alterada: a nova substitui
    if anterior and versao_tupla(ext.versao) < versao_tupla(anterior.versao) and not aceitar:
        raise ErroExtensao("confirmar", f"A extensão {ext.nome} importada é a {anterior.versao}; este arquivo é a "
                                        f"{ext.versao}, mais velha. Trocar mesmo assim?")
    os.makedirs(pasta, exist_ok=True)
    E.gravar_arquivo(destino, ext.bruto)
    return {"extensao": ext.descrever(), "anterior": anterior and anterior.versao}


def remover(pasta, id_):
    if not isinstance(id_, str) or not RE_ID.fullmatch(id_) or nome_reservado(id_):
        raise ErroExtensao("extensao_recusada", f"Id de extensão inválido: {id_!r}.")
    p = os.path.join(pasta, id_ + SUFIXO)
    if not os.path.isfile(p):
        raise ErroExtensao("extensao_ausente", f"A extensão {id_} não está importada.")
    os.remove(p)
    shutil.rmtree(os.path.join(pasta, "previas", id_), ignore_errors=True)
    return {"removida": id_}


# ------------------------------------------------------------------ geração (gerador da pasta extras e testes)

def camada_de_entradas(entradas):
    """(índice, dados) de uma camada a partir de {nome no pacote: bytes}, no formato das camadas do conteúdo."""
    indice, partes, pos, vistos = [], [], 0, {}
    for nome in sorted(entradas):
        d = entradas[nome]
        sha = hashlib.sha1(d).hexdigest()
        if sha not in vistos:
            comp = zlib.compress(d, 9)
            comp = comp if len(comp) < len(d) else bytes(d)
            partes.append(comp)
            vistos[sha] = (pos, len(comp))
            pos += len(comp)
        off, grav = vistos[sha]
        indice.append([nome.encode("gbk").hex(), len(d), grav, off, sha])
    return zlib.compress(json.dumps(indice, separators=(",", ":")).encode(), 9), b"".join(partes)


def gerar_bytes(manifesto, dados, assinar):
    """Bytes de um .yakext: manifesto (sem 'arquivos', que é preenchido aqui), dados {nome: bytes} e quem assina:
    assinar(bytes) -> 64 bytes (no gerador, o processo isolado de codigo/publicacao/assinar.py) ou, nos testes, a semente de
    teste (bytes). Zip sem data variável, para o mesmo conteúdo dar sempre o mesmo arquivo."""
    m = dict(manifesto, arquivos={n: {"tamanho": len(d), "sha256": hashlib.sha256(d).hexdigest()}
                                  for n, d in sorted(dados.items())})
    bruto_m = json.dumps(m, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8")
    assinatura = assinar(bruto_m) if callable(assinar) else ED.assinar(assinar, bruto_m)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in [(MANIFESTO, bruto_m), (ASSINATURA, assinatura)] + sorted(dados.items()):
            zi = zipfile.ZipInfo(n, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, d)
    return buf.getvalue()
