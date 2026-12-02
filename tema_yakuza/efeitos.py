"""Efeitos personalizados do gfx.pck (pasta tema_yakuza\\efeitos\\).

Cada arquivo fica em efeitos\\<grupo>\\<caminho no pacote> e é registrado em efeitos\\efeitos.json com
grupo, caminho, feature, sha256 e origem. O empacotamento aplica todos sobre o gfx.pck da base (sempre).
"""
import datetime
import hashlib
import json
import os
import sys
import re

from pck import Pck
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # yakuza-pw (projeto.py)
import projeto as PJ  # noqa: E402

AQUI = os.path.dirname(os.path.abspath(__file__))
EXT_OBRIGATORIAS = (".dds", ".tga", ".bmp", ".png", ".jpg", ".gfx")
EXT_REF = EXT_OBRIGATORIAS + (".smd", ".ecm", ".sgc", ".att", ".ski", ".bon", ".stck")
_REF = re.compile(r":\s*([^:\r\n\t]+?\.(?:" + "|".join(e[1:] for e in EXT_REF) + r"))\s*(?=$|\s)", re.I | re.M)


class EfeitosErro(Exception):
    pass


def sha(d):
    return hashlib.sha256(d).hexdigest()


class Efeitos:
    def __init__(self, pasta=None):
        self.pasta = pasta or os.path.join(AQUI, "efeitos")
        self.manifesto = os.path.join(self.pasta, "efeitos.json")
        if os.path.isfile(self.manifesto):
            with open(self.manifesto, encoding="utf-8") as f:
                self.dados = json.load(f)
        else:
            self.dados = {"nota": "Efeitos personalizados aplicados sempre sobre o gfx.pck da base "
                                  "(ver DOCUMENTACAO.md). Não edite os hashes à mão: use 'efeitos importar'.",
                          "arquivos": []}

    # ------------------------------------------------------------ básico
    @property
    def arquivos(self):
        return self.dados["arquivos"]

    def caminho_disco(self, item):
        return os.path.join(PJ.pasta_efeitos(item["grupo"]), *item["caminho"].split("\\"))

    def salvar(self):
        os.makedirs(self.pasta, exist_ok=True)
        self.arquivos.sort(key=lambda a: (a["grupo"], a["feature"], a["caminho"].lower()))
        tmp = self.manifesto + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.dados, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.manifesto)

    def assinatura(self):
        """sha256 da lista ordenada (caminho minúsculo, sha256); None se não houver efeitos."""
        if not self.arquivos:
            return None
        linhas = sorted(f"{a['caminho'].lower()}\t{a['sha256']}" for a in self.arquivos)
        return sha("\n".join(linhas).encode("utf-8"))

    def resumo(self):
        grupos = {}
        for a in self.arquivos:
            fs = grupos.setdefault(a["grupo"], [])
            if a["feature"] not in fs:
                fs.append(a["feature"])
        return {"assinatura": self.assinatura(), "grupos": grupos, "arquivos": len(self.arquivos)}

    def conferir(self):
        """Lê e confere todos os arquivos. Devolve {caminho_minúsculo: (nome_bruto_gbk, bytes)}.
        Levanta EfeitosErro listando arquivos ausentes ou com hash diferente do manifesto."""
        out, erros = {}, []
        for a in self.arquivos:
            p = self.caminho_disco(a)
            if not os.path.isfile(p):
                erros.append(f"falta {p}")
                continue
            with open(p, "rb") as f:
                d = f.read()
            if sha(d) != a["sha256"]:
                erros.append(f"{p}: conteúdo diferente do registrado em efeitos.json")
                continue
            out[a["caminho"].lower()] = (a["caminho"].encode("gbk"), d)
        if erros:
            raise EfeitosErro("Pasta de efeitos inconsistente:\n  " + "\n  ".join(erros))
        return out

    # ------------------------------------------------------------ importar
    def importar(self, de, grupo, feature, caminhos):
        """Copia entradas de um .pck (só leitura) para efeitos\\<grupo>\\. Tudo ou nada."""
        if not re.fullmatch(r"[a-z0-9_]+", grupo) or not re.fullmatch(r"[a-z0-9_]+", feature):
            raise EfeitosErro("grupo e feature: só letras minúsculas, números e _")
        por_caminho = {a["caminho"].lower(): a for a in self.arquivos}
        lidos, faltam, conflito = [], [], []
        with Pck(de) as p:
            for c in caminhos:
                c = c.replace("/", "\\").strip()
                e = p.find(c)
                if e is None:
                    faltam.append(c)
                    continue
                bruto = p.nome_bruto(e)
                nome = bruto.decode("gbk")
                if nome.encode("gbk") != bruto:
                    raise EfeitosErro(f"nome não volta igual em GBK: {nome}")
                atual = por_caminho.get(nome.lower())
                if atual and atual["grupo"] != grupo:
                    conflito.append(f"{nome} (já está no grupo '{atual['grupo']}')")
                    continue
                lidos.append((nome, p.read(e)))
        if faltam:
            raise EfeitosErro("Não existem no pacote de origem (nada foi gravado):\n  " + "\n  ".join(faltam))
        if conflito:
            raise EfeitosErro("Arquivos que já pertencem a outro grupo (nada foi gravado):\n  " + "\n  ".join(conflito))
        quando = datetime.datetime.now().isoformat(timespec="seconds")
        for nome, d in lidos:
            item = {"grupo": grupo, "caminho": nome, "feature": feature, "sha256": sha(d),
                    "origem": os.path.abspath(de), "importado_em": quando}
            destino = self.caminho_disco(item)
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            with open(destino + ".tmp", "wb") as f:
                f.write(d)
            os.replace(destino + ".tmp", destino)
            antigo = por_caminho.get(nome.lower())
            if antigo:
                self.arquivos.remove(antigo)
            self.arquivos.append(item)
            por_caminho[nome.lower()] = item
        self.salvar()
        return [n for n, _ in lidos]

    # ------------------------------------------------------------ listar
    def listar(self):
        linhas, ok = [], True
        grupos = {}
        for a in self.arquivos:
            grupos.setdefault(a["grupo"], {}).setdefault(a["feature"], []).append(a)
        for g, feats in grupos.items():
            linhas.append(f"[{g}]")
            for ft, itens in feats.items():
                linhas.append(f"  {ft}:")
                for a in itens:
                    p = self.caminho_disco(a)
                    if not os.path.isfile(p):
                        st, ok = "FALTA", False
                    else:
                        with open(p, "rb") as f:
                            st = "ok" if sha(f.read()) == a["sha256"] else "ALTERADO"
                        ok = ok and st == "ok"
                    linhas.append(f"    {st:8s} {a['caminho']}")
        linhas.append(f"{len(self.arquivos)} arquivo(s); assinatura {(self.assinatura() or '-')[:16]}")
        return linhas, ok


# ---------------------------------------------------------------- dependências

def referencias(texto):
    return {m.group(1).strip() for m in _REF.finditer(texto)}


def candidatos(ref):
    r = ref.replace("/", "\\").lstrip("\\").lower()
    if r.startswith("gfx\\"):
        return [r]
    ext = os.path.splitext(r)[1]
    if ext in (".gfx", ".sgc", ".att"):
        return ["gfx\\" + r]
    if ext in (".smd", ".ecm", ".ski", ".bon", ".stck"):
        return ["gfx\\models\\" + r, "gfx\\" + r]
    return ["gfx\\textures\\" + r, "gfx\\" + r]


def dependencias(efeitos_dados, existe):
    """efeitos_dados: {caminho_minúsculo: (bruto, bytes)}; existe(nome_minúsculo) -> bool no pacote final.
    Devolve (erros, avisos) como listas de (efeito, referência)."""
    erros, avisos = [], []
    for nome, (_, d) in sorted(efeitos_dados.items()):
        if not nome.endswith(".gfx"):
            continue
        for ref in sorted(referencias(d.decode("gbk", "replace"))):
            if any(existe(c) for c in candidatos(ref)):
                continue
            (erros if ref.lower().endswith(EXT_OBRIGATORIAS) else avisos).append((nome, ref))
    return erros, avisos
