"""Troca de "skins" de armas no elements.data (tema Yakuza, The Classic PW 1.2.6).

A troca é só no cliente: só quem aplicar a receita vê a arma diferente.

A receita também é usada pelo tema: o empacotar do tema_yakuza.py monta o elements.data da interface
(base oficial em elementos\\ + esta receita) e o instala/publica com os pacotes (ver elementos.py).
Os comandos abaixo são para testes avulsos direto no jogo.

Uso (na pasta tema_yakuza):
    python -m codigo.tema.itens.skins_armas aplicar --simular      mostra o que mudaria, sem gravar
    python -m codigo.tema.itens.skins_armas aplicar [--perguntar]  aplica skins_armas.json no data\\elements.data do jogo
    python -m codigo.tema.itens.skins_armas restaurar              devolve o elements.data original
Opções: --jogo PASTA (padrão: tema.json -> caminhos.jogo); aplicar --receita ARQ (padrão: skins_armas.json)

Receita (skins_armas.json), ids vindos de um visualizador de itens:
    {"skins": [
      {"alvo": 14891, "origem": 62392, "subtipo": "Arco", "nota": "Alma Estilhaçada como Arco: Andrômeda"}
    ]}
    alvo       id da arma que muda de aparência (lista de armas do elements.data)
    origem     id de uma arma ou arma de moda cujo visual será copiado   (ou "modelo": caminho .ecm)
    chao       "origem" (padrão) | "manter" | caminho .ecm do modelo largado no chão
    icone      "manter" (padrão) | "origem"
    subtipo    opcional, EXPERIMENTAL: muda o tipo da arma (ex.: "Arco") para usar as animações desse
               tipo. Só aceita subtipos do mesmo grupo (Besta/Arco/Funda = "Longo Alcance").
               Projétil e atributos não mudam.
    ativo      false desliga a entrada sem apagá-la
    nome_alvo  opcional: se presente, tem de ser igual ao nome atual do alvo
    nota       texto livre

Funcionamento do aplicar:
    - a 1ª vez guarda o elements.data atual como data\\elements.data.skins_original;
    - reaplicar parte sempre desse original (editar a receita e aplicar de novo funciona);
    - se o servidor atualizar o elements.data, o arquivo novo vira o original e a receita é reaplicada.
"""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict

from pck import PckError, abrir_leitura

AQUI = os.path.dirname(os.path.abspath(__file__))
try:  # no repositório as receitas ficam em conteudo\\receitas; ao lado do motor (PC do jogador) não há projeto.py
    import projeto as PJ
    RECEITAS = PJ.RECEITAS
except ImportError:
    RECEITAS = AQUI
RECEITA = os.path.join(RECEITAS, "skins_armas.json")
# receita pública (mesmo formato): só as skins que podem ir no elements.data público (desde a v1.0.0)
RECEITA_PUBLICA = os.path.join(RECEITAS, "skins_armas_public.json")

VERSAO_ELEMENTS = 0x30000091  # The Classic PW 1.2.6
VAZIO = "0"
CAMPO = 128

# tamanhos dos registros das primeiras listas do elements.data
TAM_ADDON, TAM_MAJ, TAM_SUB, TAM_ARMA = 84, 68, 356, 1424
# registro de arma (WEAPON_ESSENCE)
A_SUB, A_NOME, A_PROJ = 8, 12, 76
A_DIR, A_ESQ, A_CHAO, A_ICONE = 80, 208, 336, 464
# registro de moda (FASHION_ESSENCE); armas de moda têm modelo na mão direita e/ou esquerda
TAM_MODA = 736
M_NOME, M_CHAO, M_ICONE, M_ACAO, M_DIR, M_ESQ = 12, 108, 236, 412, 444, 572
MARCA_MODA = "时装动作_".encode("gbk")
# tipo de ação (a animação do personagem): no subtipo de arma e na arma de moda (a moda vale para essa ação)
S_ACAO, M_TIPO_ACAO = 352, 704
A_NIVEL = 612  # nível exigido da arma

# grupos de arma usados pelas classes da 1.2.6 (id do tipo maior, nome de conferência, classes que usam);
# lista de permitidos: grupo fora dela (Adagas, Orbe, Sabre, Foice, Chicote Longo ou um novo) fica escondido
GRUPOS_126 = {
    1: ("Espada", ("Guerreiro",)),
    5: ("Acha", ("Guerreiro", "Bárbaro")),
    9: ("Machado/Martelo", ("Guerreiro", "Bárbaro")),
    13: ("Longo Alcance", ("Arqueiro",)),
    182: ("Punhos", ("Guerreiro",)),
    292: ("Magia", ("Mago", "Sacerdote", "Feiticeira")),
}
# subtipos que não são armas de verdade (escondidos pelo nome, em qualquer grupo)
SUBTIPOS_ESCONDIDOS = ("item com limite de tempo", "usado para teste")
# nomes dos tipos de ação, para mostrar a categoria das armas de moda
NOMES_ACAO = {0: "Uma mão", 1: "Duas curtas", 2: "Haste longa", 3: "Duplas pesadas", 4: "Pesada de duas mãos",
              5: "Chicote", 6: "Arco", 7: "Besta", 8: "Punhos", 9: "Funda", 11: "Adagas", 12: "Orbe", 13: "Sabre",
              14: "Foice"}
# objetos que não são armas, na pasta do modelo da moda: só para o aviso de "temática" (nunca bloqueia)
TEMATICOS = ("灯", "猎枪", "铳", "拨浪鼓", "拳击", "元宝", "饺子", "馒头", "棒球", "毛笔", "伞", "糖", "胡琴", "葫芦",
             "酒瓶", "钉耙", "铜镲", "鞭炮", "魔镜", "乒乓", "胡萝卜", "香蕉", "大葱", "木槌", "甘蔗", "铁锹", "巴掌",
             "手套", "冰淇淋", "羊", "玉米", "笛子", "芭蕉扇", "香肠", "熊猫", "昊天塔", "崆峒印", "生化", "番茄",
             "饭团", "河豚", "金鱼", "罐子", "pack")


# ================================================================ util

def sair(msg):
    sys.exit(f"ERRO: {msg}")


def md5_bytes(b):
    return hashlib.md5(b).hexdigest()


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def norm(caminho):
    """Caminho comparável: barras invertidas, minúsculas; '' e '0' = vazio."""
    c = (caminho or "").strip().replace("/", "\\").lower()
    return "" if c in ("", VAZIO) else c


def pasta_jogo(args):
    if args.jogo:
        return args.jogo
    with open(os.path.join(RECEITAS, "tema.json"), encoding="utf-8") as f:
        return json.load(f)["caminhos"]["jogo"]


def jogo_aberto():
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ElementClient.exe", "/FO", "CSV", "/NH"],
                           capture_output=True, timeout=30)
    except Exception as ex:
        sair(f"não consegui verificar se o jogo está aberto ({ex}). Nada foi gravado.")
    return '"elementclient.exe"' in r.stdout.decode("ascii", "replace").lower()


def gravar_atomico(destino, dados):
    tmp = destino + ".novo"
    with open(tmp, "wb") as f:
        f.write(dados)
    if md5(tmp) != md5_bytes(dados):
        os.remove(tmp)
        raise OSError(f"cópia corrompida ao gravar {destino}")
    os.replace(tmp, destino)


# ================================================================ elements.data

class Arma:
    moda = False

    def __init__(self, el, off):
        self.off = off
        self.id, self.maj, self.sub = struct.unpack_from("<3I", el.d, off)
        self.nome = el.wstr(off + A_NOME)
        self.projetil = el.u32(off + A_PROJ)
        self.dir, self.esq = el.str(off + A_DIR), el.str(off + A_ESQ)
        self.chao, self.icone = el.str(off + A_CHAO), el.str(off + A_ICONE)
        self.nivel = el.u32(off + A_NIVEL)

    @property
    def maos(self):
        return (bool(norm(self.dir)), bool(norm(self.esq)))


class ArmaModa(Arma):
    moda = True

    def __init__(self, el, off):
        self.off = off
        self.id, self.maj, self.sub = struct.unpack_from("<3I", el.d, off)
        self.nome = el.wstr(off + M_NOME)
        self.projetil = 0
        self.dir, self.esq = el.str(off + M_DIR), el.str(off + M_ESQ)
        self.chao, self.icone = el.str(off + M_CHAO), el.str(off + M_ICONE)
        self.acao = el.str(off + M_ACAO, 32)
        self.tipo_acao = el.u32(off + M_TIPO_ACAO)
        self.nivel = 0


class Elementos:
    def __init__(self, path=None, dados=None):
        self.d = bytearray(dados if dados is not None else open(path, "rb").read())
        if len(self.d) < 16:
            raise ValueError("arquivo pequeno demais")
        self.versao = self.u32(0)
        self._ler_tipos_e_armas()
        self._moda = None

    # --- leitura de campos
    def str(self, off, n=CAMPO):
        return bytes(self.d[off:off + n]).split(b"\0")[0].decode("gbk", "replace")

    def wstr(self, off, n=64):
        return bytes(self.d[off:off + n]).decode("utf-16le", "replace").split("\0")[0]

    def u32(self, off):
        return struct.unpack_from("<I", self.d, off)[0]

    # --- listas 0..3: complementos, tipos maiores, subtipos, armas
    def _ler_tipos_e_armas(self):
        if self.versao != VERSAO_ELEMENTS:
            raise ValueError(f"versão {self.versao:#x} não suportada (esperado {VERSAO_ELEMENTS:#x})")
        try:
            o = 8
            o += 4 + self.u32(o) * TAM_ADDON
            n = self.u32(o)
            self.maiores = {self.u32(o + 4 + k * TAM_MAJ): self.wstr(o + 8 + k * TAM_MAJ) for k in range(n)}
            o += 4 + n * TAM_MAJ
            n = self.u32(o)
            self.subtipos = {self.u32(o + 4 + k * TAM_SUB): self.wstr(o + 8 + k * TAM_SUB) for k in range(n)}
            self.acao_sub = {self.u32(o + 4 + k * TAM_SUB): self.u32(o + 4 + k * TAM_SUB + S_ACAO) for k in range(n)}
            o += 4 + n * TAM_SUB
            n = self.u32(o)
            ini, fim = o + 4, o + 4 + n * TAM_ARMA
            if fim + 72 > len(self.d):
                raise ValueError("lista de armas passa do fim do arquivo")
            # depois das armas vem a lista de tipos de armadura: contagem pequena + id + nome UTF-16
            prox_n = self.u32(fim)
            if not 0 < prox_n < 1000 or not self.wstr(fim + 8):
                raise ValueError("a lista depois das armas não é a esperada")
        except struct.error:
            raise ValueError("estrutura das listas iniciais não reconhecida")
        if not self.maiores or not self.subtipos:
            raise ValueError("listas de tipos de arma vazias")
        self.armas = [Arma(self, ini + k * TAM_ARMA) for k in range(n)]
        self.arma_por_id = {a.id: a for a in self.armas}
        if len(self.arma_por_id) != n:
            raise ValueError("ids de arma repetidos")
        if not all(a.maj in self.maiores and a.sub in self.subtipos for a in self.armas):
            raise ValueError("tipos das armas não batem com as listas de tipos")
        # disposição das mãos mais comum para cada (maior, subtipo)
        cont = defaultdict(Counter)
        for a in self.armas:
            if a.maos != (False, False):
                cont[(a.maj, a.sub)][a.maos] += 1
        self.maos_do_tipo = {k: c.most_common(1)[0][0] for k, c in cont.items()}
        self.armas_do_tipo = Counter((a.maj, a.sub) for a in self.armas)

    # --- lista de moda (achada pela ação "时装动作_" das armas de moda); só leitura
    def _ok_moda(self, q):
        if q < 4 or q + TAM_MODA > len(self.d):
            return False
        if not 0 < self.u32(q) < 10_000_000:
            return False
        for o in (M_CHAO, M_ICONE, M_DIR, M_ESQ):
            s = bytes(self.d[q + o:q + o + CAMPO]).split(b"\0")[0]
            if s not in (b"", b"0") and not s.lower().endswith((b".ecm", b".smd", b".dds")):
                return False
        return True

    @property
    def armas_moda(self):
        if self._moda is not None:
            return self._moda
        self._moda = []
        i = self.d.find(MARCA_MODA)
        while i >= 0:
            q = i - M_ACAO
            if self._ok_moda(q):
                a = q
                while self._ok_moda(a - TAM_MODA):
                    a -= TAM_MODA
                n = self.u32(a - 4)
                if n > 0 and a + n * TAM_MODA <= len(self.d) and self._ok_moda(a + (n - 1) * TAM_MODA):
                    regs = (ArmaModa(self, a + k * TAM_MODA) for k in range(n))
                    self._moda = [r for r in regs if norm(r.dir) or norm(r.esq)]
                    break
            i = self.d.find(MARCA_MODA, i + 1)
        return self._moda

    def item(self, id_):
        a = self.arma_por_id.get(id_)
        if a is not None:
            return a
        return next((m for m in self.armas_moda if m.id == id_), None)

    # --- escrita
    def gravar_str(self, off, valor):
        b = valor.encode("gbk")
        if len(b) >= CAMPO:
            raise ValueError(f"caminho longo demais ({len(b)} bytes, máximo {CAMPO - 1}): {valor}")
        self.d[off:off + CAMPO] = b + b"\0" * (CAMPO - len(b))


# ================================================================ compatibilidade (tipo de ação e grupos da 1.2.6)

def e_teste(nome):
    n = (nome or "").strip().lower()
    return n.startswith("n/a") or "测试" in n or n == "cancelar"


def grupo_visivel(el, maj):
    g = GRUPOS_126.get(maj)
    return g is not None and sem_acento(el.maiores.get(maj, "")) == sem_acento(g[0])


def subtipo_visivel(el, sub):
    return sem_acento(el.subtipos.get(sub, "")).strip() not in SUBTIPOS_ESCONDIDOS


def tipo_visivel(el, maj, sub):
    return grupo_visivel(el, maj) and subtipo_visivel(el, sub)


def tematica(item):
    if not item.moda:
        return False
    m = norm(item.dir) or norm(item.esq)
    pasta = m.rsplit("\\", 2)[-2] if m.count("\\") >= 1 else m
    return any(t in pasta for t in TEMATICOS)


def tipos_da_acao(el, acao, so_visiveis=False):
    """(grupo, subtipo) das armas comuns com esse tipo de ação, do mais comum para o menos comum."""
    tipos = [(n, k) for k, n in el.armas_do_tipo.items()
             if el.acao_sub.get(k[1]) == acao and (not so_visiveis or tipo_visivel(el, *k))]
    return [k for _n, k in sorted(tipos, key=lambda t: (-t[0], t[1]))]


def grupos_do_visual(el, item, so_visiveis=False):
    """Grupos para os quais o item serve de visual: o grupo da arma comum, ou os grupos com a ação da moda."""
    if not item.moda:
        return {item.maj} if not so_visiveis or tipo_visivel(el, item.maj, item.sub) else set()
    return {maj for maj, _sub in tipos_da_acao(el, item.tipo_acao, so_visiveis)}


def acao_do_item(el, item):
    return item.tipo_acao if item.moda else el.acao_sub.get(item.sub)


def compatibilidade(el, alvo, item, so_visiveis=False):
    """'igual' (mesmo subtipo ou mesma animação), 'grupo' (mesmo grupo) ou None (outro grupo: recusado)."""
    if alvo.maj not in grupos_do_visual(el, item, so_visiveis):
        return None
    if item.moda:
        return "igual" if item.tipo_acao == el.acao_sub.get(alvo.sub) else "grupo"
    return "igual" if item.sub == alvo.sub else "grupo"


def subtipo_para_animacao(el, alvo, item, so_visiveis=False):
    """Subtipo que dá ao alvo a animação do visual, ou None quando a animação já é a mesma."""
    if acao_do_item(el, item) == el.acao_sub.get(alvo.sub):
        return None
    if not item.moda:
        return item.sub if item.maj == alvo.maj else None
    cand = [s for maj, s in tipos_da_acao(el, item.tipo_acao, so_visiveis) if maj == alvo.maj]
    return cand[0] if cand else None


# ================================================================ pacotes do jogo

class Pacotes:
    """Abre os .pck do jogo sob demanda, pelo 1º nome do caminho (models\\... -> models.pck + .pkx)."""

    def __init__(self, jogo, aviso=print):
        self.jogo = jogo
        self.abertos = {}
        self.aviso = aviso  # o motor do instalador passa outra função: a saída dele é o protocolo JSON

    def existe(self, caminho):
        c = norm(caminho)
        if not c or "\\" not in c:
            return False
        nome = c.split("\\")[0]
        if nome not in self.abertos:
            p = os.path.join(self.jogo, nome + ".pck")
            try:
                self.abertos[nome] = abrir_leitura(p) if os.path.isfile(p) else None
            except (PckError, OSError, struct.error) as ex:
                self.aviso(f"  aviso: não consegui abrir {p} ({ex})")
                self.abertos[nome] = None
        p = self.abertos[nome]
        return p is not None and p.find(c) is not None

    def fechar(self):
        for p in self.abertos.values():
            if p:
                p.close()


# ================================================================ receita

class ReceitaInvalida(ValueError):
    def __init__(self, erros):
        self.erros = erros
        super().__init__("a receita tem problemas:\n" + "\n".join(erros))


def ler_receita(path=None):
    """Entradas ativas da receita. ValueError se o arquivo não existir ou não for JSON válido."""
    path = path or RECEITA
    if not os.path.isfile(path):
        raise ValueError(f"receita não encontrada: {path}")
    try:
        with open(path, encoding="utf-8") as f:
            r = json.load(f)
    except json.JSONDecodeError as ex:
        raise ValueError(f"{path} não é um JSON válido ({ex})")
    return [s for s in r.get("skins", []) if s.get("ativo", True)]


def carregar_receita(path=None):
    try:
        return ler_receita(path)
    except ValueError as ex:
        sair(str(ex))


CAMPOS_ASSINATURA = ("alvo", "origem", "modelo", "chao", "icone", "subtipo")


def entradas_normalizadas(skins):
    """Entradas ativas só com os campos que mudam o resultado (sem nota/nome_alvo), ordenadas por alvo."""
    return sorted(({k: s[k] for k in CAMPOS_ASSINATURA if k in s} for s in skins), key=lambda e: str(e.get("alvo")))


def aplicar_receita(el, pacotes, skins):
    """Valida a receita inteira e, se tudo bater, grava as trocas em el.d.

    Devolve os planos [(alvo, origem|None, mudanças)]. ReceitaInvalida (com todos os erros) se algo falhar;
    nesse caso el.d não é alterado."""
    erros, planos = [], []
    repetidos = [a for a, n in Counter(s.get("alvo") for s in skins).items() if n > 1]
    if repetidos:
        erros.append(f"  alvos repetidos na receita: {repetidos}")
    for s in skins:
        try:
            planos.append(planejar(el, pacotes, s))
        except (ValueError, UnicodeEncodeError) as ex:
            erros.append(f"  alvo {s.get('alvo')}: {ex}")
    if erros:
        raise ReceitaInvalida(erros)
    for _alvo, _org, mud in planos:
        for _desc, off, tipo, _antigo, novo in mud:
            if tipo == "str":
                el.gravar_str(off, novo)
            else:
                struct.pack_into("<I", el.d, off, novo)
    return planos


def conferir_resultado(dados, planos):
    """Relê o resultado com o mesmo parser e confere cada campo gravado. ValueError se algo não bater."""
    conf = Elementos(dados=dados)
    for alvo, _org, mud in planos:
        if conf.arma_por_id[alvo.id].off != alvo.off:
            raise ValueError("verificação falhou (posição do registro mudou)")
        for desc, off, tipo, _antigo, novo in mud:
            lido = conf.str(off) if tipo == "str" else conf.u32(off)
            if lido != novo:
                raise ValueError(f"verificação falhou em {alvo.id} ({desc})")
    return conf


def descrever_planos(el, planos, saida=print):
    for alvo, org, mud in planos:
        orig = f"{org.nome} ({org.id}{', moda' if org.moda else ''})" if org else "modelo direto"
        saida(f"\n{alvo.nome} ({alvo.id}, {el.subtipos[alvo.sub]})  <-  {orig}")
        if not mud:
            saida("  (nada muda)")
        for desc, _off, _tipo, antigo, novo in mud:
            saida(f"  {desc}:\n      {antigo or '(vazio)'}\n   -> {novo or '(vazio)'}")


def resolver_subtipo(el, alvo, valor):
    if valor in (None, ""):
        return None
    grupo = sorted({s for (maj, s) in el.maos_do_tipo if maj == alvo.maj})
    if isinstance(valor, int):
        cand = [valor] if valor in grupo else []
    else:
        cand = [s for s in grupo if sem_acento(el.subtipos[s]) == sem_acento(str(valor))]
    if len(cand) != 1:
        nomes = ", ".join(f"{el.subtipos[s]} ({s})" for s in grupo)
        raise ValueError(f"subtipo {valor!r} inválido para {alvo.nome} ({el.maiores[alvo.maj]}). Opções: {nomes}")
    return cand[0]


def planejar(el, pacotes, s):
    """Devolve (alvo, origem|None, [(descrição, offset, tipo, valor_antigo, valor_novo)])."""
    if not isinstance(s.get("alvo"), int):
        raise ValueError("'alvo' precisa ser o id (número) de uma arma")
    alvo = el.arma_por_id.get(s["alvo"])
    if alvo is None:
        moda = next((m for m in el.armas_moda if m.id == s["alvo"]), None)
        extra = f" (é a arma de moda {moda.nome!r}; só armas comuns podem ser alvo)" if moda else ""
        raise ValueError(f"não é uma arma da lista de armas{extra}")
    if s.get("nome_alvo") and s["nome_alvo"] != alvo.nome:
        raise ValueError(f"o alvo se chama {alvo.nome!r}, a receita esperava {s['nome_alvo']!r}")
    if ("origem" in s) == ("modelo" in s):
        raise ValueError("informe 'origem' (id de item) ou 'modelo' (caminho .ecm), exatamente um dos dois")

    if "origem" in s:
        org = el.item(s["origem"]) if isinstance(s["origem"], int) else None
        if org is None:
            raise ValueError(f"origem {s['origem']} não encontrada (nem arma nem arma de moda)")
        if org.id == alvo.id:
            raise ValueError("origem igual ao alvo")
        if not (norm(org.dir) or norm(org.esq)):
            raise ValueError(f"a origem {org.nome} ({org.id}) não tem modelo de arma")
        if compatibilidade(el, alvo, org) is None:
            raise ValueError(f"o visual {org.nome} ({org.id}) é de outro grupo de arma; o alvo é "
                             f"{el.maiores[alvo.maj]} ({el.subtipos[alvo.sub]})")
        m_dir = org.dir if norm(org.dir) else org.esq
        m_esq = org.esq if norm(org.esq) else org.dir
        chao_org, icone_org = org.chao, org.icone
    else:
        org = None
        m_dir = m_esq = chao_org = s["modelo"]
        icone_org = None

    novo_sub = resolver_subtipo(el, alvo, s.get("subtipo"))
    sub_final = novo_sub if novo_sub is not None else alvo.sub
    usa_dir, usa_esq = el.maos_do_tipo.get((alvo.maj, sub_final), alvo.maos)
    if usa_dir and not usa_esq:
        novo_dir, novo_esq = m_dir, VAZIO
    elif usa_esq and not usa_dir:
        novo_dir, novo_esq = VAZIO, m_esq
    else:
        novo_dir, novo_esq = m_dir, m_esq

    chao = s.get("chao", "origem")
    novo_chao = alvo.chao if chao == "manter" else (chao_org if chao == "origem" else chao)
    icone = s.get("icone", "manter")
    if icone not in ("manter", "origem"):
        raise ValueError("'icone' deve ser 'manter' ou 'origem'")
    if icone == "origem" and not icone_org:
        raise ValueError("'icone': 'origem' precisa de uma 'origem' por id")
    novo_icone = icone_org if icone == "origem" else alvo.icone

    for m in dict.fromkeys(x for x in (novo_dir, novo_esq, novo_chao) if norm(x)):
        if not pacotes.existe(m):
            raise ValueError(f"modelo não existe nos pacotes do jogo: {m}")

    mud = []
    for desc, off, antigo, novo in (("mão direita", A_DIR, alvo.dir, novo_dir),
                                    ("mão esquerda", A_ESQ, alvo.esq, novo_esq),
                                    ("chão", A_CHAO, alvo.chao, novo_chao),
                                    ("ícone", A_ICONE, alvo.icone, novo_icone)):
        if norm(antigo) != norm(novo) or (norm(novo) and antigo != novo):
            novo.encode("gbk")  # UnicodeEncodeError vira erro da entrada
            if len(novo.encode("gbk")) >= CAMPO:
                raise ValueError(f"caminho longo demais para o campo ({desc}): {novo}")
            mud.append((desc, alvo.off + off, "str", antigo, novo))
    if novo_sub is not None and novo_sub != alvo.sub:
        mud.append((f"subtipo (EXPERIMENTAL) {el.subtipos[alvo.sub]} -> {el.subtipos[novo_sub]}",
                    alvo.off + A_SUB, "u32", alvo.sub, novo_sub))
    return alvo, org, mud


# ================================================================ comandos

def caminhos_dados(jogo):
    data = os.path.join(jogo, "data")
    return (os.path.join(data, "elements.data"), os.path.join(data, "elements.data.skins_original"),
            os.path.join(data, "elements.data.skins_estado.json"))


def ler_estado(path):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def cmd_aplicar(args):
    jogo = pasta_jogo(args)
    atual, original, estado_p = caminhos_dados(jogo)
    if not os.path.isfile(atual):
        sair(f"não achei {atual}")
    print(f"Jogo: {jogo}")
    estado = ler_estado(estado_p)
    md5_atual = md5(atual)
    if estado and estado.get("md5_gravado") == md5_atual:
        if not os.path.isfile(original) or md5(original) != estado.get("md5_original"):
            sair(f"o elements.data do jogo tem skins aplicadas, mas o original ({original}) sumiu ou mudou. "
                 "Nada foi gravado.")
        base_path, base_nova = original, False
        print("Base: elements.data original guardado (as skins são refeitas a partir dele).")
    else:
        base_path, base_nova = atual, True
        print("Base: elements.data atual do jogo" +
              (" (mudou desde a última aplicação: provavelmente atualização do servidor)." if estado else "."))

    try:
        el = Elementos(base_path)
    except ValueError as ex:
        sair(f"{base_path}: elements.data não suportado ({ex}). Nada foi gravado.")
    skins = carregar_receita(args.receita)
    pacotes = Pacotes(jogo)
    try:
        planos = aplicar_receita(el, pacotes, skins)
    except ReceitaInvalida as ex:
        sair("a receita tem problemas, nada foi gravado:\n" + "\n".join(ex.erros))
    finally:
        pacotes.fechar()
    descrever_planos(el, planos)
    if not planos:
        print("\nA receita não tem entradas ativas: o elements.data ficará igual ao original.")

    if args.simular:
        print("\n--simular: nada foi gravado.")
        return
    if args.perguntar and input("\nAplicar essas trocas no jogo? (s/N) ").strip().lower() not in ("s", "sim"):
        print("Cancelado. Nada foi gravado.")
        return
    if jogo_aberto():
        sair("o jogo (ElementClient.exe) está aberto. Feche o jogo e rode de novo. Nada foi gravado.")

    # confere o resultado com o mesmo parser antes de gravar
    final = bytes(el.d)
    try:
        conferir_resultado(final, planos)
    except ValueError as ex:
        sair(f"{ex}. Nada foi gravado.")

    try:
        if base_nova:
            gravar_atomico(original, open(atual, "rb").read())
        gravar_atomico(atual, final)
    except OSError as ex:
        sair(f"falha ao gravar ({ex}).")
    estado = {"md5_original": md5(original), "md5_gravado": md5(atual),
              "skins": [{"alvo": a.id, "nome": a.nome, "origem": o.id if o else None} for a, o, _ in planos]}
    with open(estado_p, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=2)
    print(f"\nPronto: {len(planos)} skin(s) aplicada(s) em {atual}.")
    print(f"Original guardado em {original}. Para desfazer: python -m codigo.tema.itens.skins_armas restaurar")
    print("Atenção: isto é um teste avulso. O elements.data da interface é montado pelo tema (base oficial + "
          "skins_armas.json): o próximo instalar/restaurar/sincronizar do tema_yakuza.py substitui este arquivo.")


def cmd_restaurar(args):
    jogo = pasta_jogo(args)
    atual, original, estado_p = caminhos_dados(jogo)
    estado = ler_estado(estado_p)
    if not estado:
        sair("não há skins aplicadas por este script neste jogo.")
    if not os.path.isfile(atual) or md5(atual) != estado.get("md5_gravado"):
        print("O elements.data do jogo já não é o que este script gravou (o servidor/launcher deve ter atualizado).")
        print("Nada a restaurar; o arquivo do jogo não foi alterado. Limpando os arquivos auxiliares.")
    else:
        if jogo_aberto():
            sair("o jogo (ElementClient.exe) está aberto. Feche o jogo e rode de novo. Nada foi alterado.")
        if not os.path.isfile(original) or md5(original) != estado.get("md5_original"):
            sair(f"o original guardado mudou ou sumiu: {original}. Nada foi alterado.")
        try:
            gravar_atomico(atual, open(original, "rb").read())
        except OSError as ex:
            sair(f"falha ao restaurar ({ex}).")
        print(f"elements.data original devolvido: {atual}")
    for p in (original, estado_p):
        if os.path.isfile(p):
            os.remove(p)


def main():
    ap = argparse.ArgumentParser(description="Troca de skins de armas no elements.data")
    ap.add_argument("--jogo", help="pasta do jogo (padrão: tema.json -> caminhos.jogo)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("aplicar", help="aplica skins_armas.json no elements.data do jogo")
    a.add_argument("--receita", help="outra receita (padrão: skins_armas.json ao lado do script)")
    a.add_argument("--simular", action="store_true", help="só mostra o que mudaria")
    a.add_argument("--perguntar", action="store_true", help="mostra as trocas e pede confirmação antes de gravar")
    a.set_defaults(f=cmd_aplicar)
    sub.add_parser("restaurar", help="devolve o elements.data original").set_defaults(f=cmd_restaurar)
    args = ap.parse_args()
    args.f(args)


if __name__ == "__main__":
    main()
