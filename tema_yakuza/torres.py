"""Anel de alcance das torres da TW (tema Yakuza). EXTRA: só na distribuição com extras, com as skins.

Receita: torres_alcance.json. Com ela ativa, a montagem do elements.data (elementos.py):
- aponta o file_model das torres da receita para .ecm novos no pacote de apoio (shaders.pck);
- gera o pacote de apoio: a base oficial + os .ecm com o anel + cópias dos arquivos dos modelos
  (o jogo não carrega a malha do models.pck a partir de um .ecm em outro pacote);
- gera os arquivos soltos, fora dos .pck: os .gfx e as texturas da variante de desenho ativa.

Variantes de desenho: cada variante dá um estilo ao papel "agressao" (1º raio do
modelo) e ao papel "ataque" (2º raio, só no nível 1). O estilo define textura, raio da linha, mistura
(aditiva/alfa), alfa da cor e fade opcional. A variante "linha" gera exatamente os arquivos da v1.0.0.

Fatos do cliente que moldam o formato (testes de 05 a 07/11/2026, teste_alcance_torres\\LEIA-ME.md):
- o ElementClient.exe só lê .gfx até a MOXTVersion 103;
- FxFilePath com ".." dá modelo ERR; .gfx e textura soltos em <jogo>\\gfx\\ carregam;
- o decal em grade (elemento 210) com AffByScl 1 segue o GfxScale e acompanha o terreno.
"""
import hashlib
import json
import os
import re
import struct
from collections import Counter

from pck import PckError, abrir_leitura, gravar_com_trocas

AQUI = os.path.dirname(os.path.abspath(__file__))
RECEITA = os.path.join(AQUI, "torres_alcance.json")
CAMPO = 128
# registro de monstro (MONSTER_ESSENCE, 1664 bytes)
M_ID, M_MODELO, M_ATAQUE, M_AGRESSAO = 0, 144, 668, 708
VERSAO_GFX_MAX = 103
PACOTES_PUBLICOS = ("surfaces.pck", "interfaces.pck", "gfx.pck", "trees.pck")
TIMES = ("vermelho", "azul")
PAPEIS = ("agressao", "ataque")
ESTILO_LEGADO = "linha"            # gera anel_<time>.gfx com o modelo intacto (só o Color muda), como na v1.0.0
MISTURAS = {"aditiva": (5, 2), "alfa": (5, 6)}   # (SrcBlend, DestBlend)
# Se a rodada 1 mostrar que o cliente multiplica FadeStart/FadeEnd pelo GfxScale, trocar para True.
FADE_DIVIDIR_POR_ESCALA = False


class ReceitaTorresInvalida(ValueError):
    def __init__(self, erros):
        self.erros = erros
        super().__init__("a receita torres_alcance.json tem problemas:\n" + "\n".join(erros))


def sha256(dados):
    return hashlib.sha256(dados).hexdigest()


def norm(caminho):
    return (caminho or "").strip().replace("/", "\\").strip("\\").lower()


# ================================================================ receita

def ler_receita(path=None):
    """Receita inteira (dict). ValueError se o arquivo não existir ou não for JSON válido."""
    path = path or RECEITA
    if not os.path.isfile(path):
        raise ValueError(f"receita não encontrada: {path}")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as ex:
        raise ValueError(f"{path} não é um JSON válido ({ex})")


def ativa(receita):
    return bool(receita and receita.get("ativo"))


def nome_variante(r):
    return r.get("variante_ativa", ESTILO_LEGADO) if r.get("variantes") else ESTILO_LEGADO


def receita_normalizada(r):
    """Só o que muda o resultado (sem notas), para a assinatura. Com a variante "linha", igual à da v1.0.0."""
    ef = {k: v for k, v in r["efeito"].items() if k != "nota"}
    modelos = [{"nome": m["nome"], "pasta": m["pasta"], "time": m["time"], "raios": [float(x) for x in m["raios"]],
                "torres": sorted(({"id": t["id"], "ataque": float(t["ataque"]), "agressao": float(t["agressao"])}
                                  for t in m["torres"]), key=lambda t: t["id"])}
               for m in r["modelos"]]
    out = {"pacote_apoio": r["pacote_apoio"], "pasta_apoio": norm(r["pasta_apoio"]),
           "pasta_modelos": norm(r["pasta_modelos"]), "efeito": ef,
           "modelos": sorted(modelos, key=lambda m: m["nome"])}
    nome = nome_variante(r)
    variante = (r.get("variantes") or {}).get(nome) or {}
    if nome != ESTILO_LEGADO or any(estilos_do_papel(variante, p) not in ([], [ESTILO_LEGADO]) for p in PAPEIS):
        estilos = r.get("estilos") or {}
        out["variante"] = {"nome": nome, **{p: [{"estilo": e, **{k: v for k, v in (estilos.get(e) or {}).items()
                                                                  if k != "nota"}}
                                                for e in estilos_do_papel(variante, p)]
                                            for p in PAPEIS}}
    return out


def estilos_do_papel(variante, papel):
    """Lista de estilos do papel numa variante: um nome só ou uma lista (camadas, desenhadas na ordem)."""
    v = (variante or {}).get(papel)
    if v is None:
        return []
    return [v] if isinstance(v, str) else list(v)


def cor_int(hexa):
    """'C8FF3A2A' -> inteiro com sinal, como o .gfx grava o Color."""
    v = int(hexa, 16)
    if not 0 <= v <= 0xFFFFFFFF or len(hexa) != 8:
        raise ValueError
    return v - (1 << 32) if v & 0x80000000 else v


def caber(caminho, limite=CAMPO):
    b = caminho.encode("gbk")
    if len(b) >= limite:
        raise ValueError(f"caminho longo demais ({len(b)} bytes, máximo {limite - 1}): {caminho}")
    return b


CAMPOS_ESTILO_GFX = ("SrcBlend", "DestBlend", "FadeByDist", "FadeStart", "FadeEnd")


def trocar_campos_gfx(txt, trocas):
    """Troca o valor de cada 'Campo: valor' (uma ocorrência cada) no texto do .gfx."""
    for campo, valor in trocas:
        novo = (campo + ": " + valor).encode("gbk")
        txt, n = re.subn(rb"^" + campo.encode() + rb": [^\r\n]*", lambda _m, b=novo: b, txt, count=1, flags=re.M)
        if n != 1:
            raise ValueError(f"campo {campo} não encontrado no modelo do .gfx")
    return txt


class Receita:
    """Receita validada (só a forma e os arquivos do tema; o elements.data e os pacotes vêm depois)."""

    def __init__(self, r, base_dir=AQUI):
        erros = []
        self.r = r
        for k in ("pacote_apoio", "pasta_apoio", "pasta_modelos", "efeito", "modelos"):
            if k not in r:
                erros.append(f"  falta o campo '{k}'")
        if erros:
            raise ReceitaTorresInvalida(erros)
        self.pacote = r["pacote_apoio"].lower()
        if not self.pacote.endswith(".pck") or "\\" in self.pacote or "/" in self.pacote:
            erros.append(f"  pacote_apoio inválido: {r['pacote_apoio']}")
        elif self.pacote in PACOTES_PUBLICOS:
            erros.append(f"  pacote_apoio não pode ser um pacote público: {self.pacote}")
        self.apoio = norm(r["pasta_apoio"])
        if self.apoio.split("\\")[0] + ".pck" != self.pacote:
            erros.append(f"  pasta_apoio ({r['pasta_apoio']}) não fica no {self.pacote} "
                         "(o cliente escolhe o pacote pela primeira pasta)")
        self.pasta_modelos = norm(r["pasta_modelos"])
        ef = r["efeito"]
        self.modelo_gfx = os.path.join(base_dir, ef.get("modelo", ""))
        self.textura = os.path.join(base_dir, ef.get("textura", ""))
        self.pasta_gfx = norm(ef.get("pasta_gfx"))
        self.pasta_tex = norm(ef.get("pasta_textura"))
        if not self.pasta_gfx.startswith("gfx\\") or ".." in self.pasta_gfx:
            erros.append(f"  efeito.pasta_gfx tem de ficar dentro de gfx\\ e sem '..': {ef.get('pasta_gfx')}")
        if not self.pasta_tex.startswith("gfx\\textures\\") or ".." in self.pasta_tex:
            erros.append(f"  efeito.pasta_textura tem de ficar dentro de gfx\\textures\\ e sem '..': "
                         f"{ef.get('pasta_textura')}")
        try:
            self.raio_linha = float(ef["raio_linha"])
            if self.raio_linha <= 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            erros.append("  efeito.raio_linha tem de ser um número positivo")
            self.raio_linha = 1.0
        self.cores = {}
        for time, hexa in (ef.get("cores") or {}).items():
            try:
                self.cores[time] = cor_int(str(hexa))
            except ValueError:
                erros.append(f"  efeito.cores.{time}: cor ARGB inválida ({hexa}); use 8 dígitos hexadecimais")
        self.modelo_txt = None
        if not os.path.isfile(self.modelo_gfx):
            erros.append(f"  modelo do .gfx não encontrado: {self.modelo_gfx}")
        else:
            self.modelo_txt = open(self.modelo_gfx, "rb").read()
            erros += [f"  {self.modelo_gfx}: {e}" for e in self._validar_gfx(self.modelo_txt)]
        if not os.path.isfile(self.textura):
            erros.append(f"  textura não encontrada: {self.textura}")
        self.estilos, self.variante, self.variante_nome = {}, {}, ESTILO_LEGADO
        erros += self._ler_variantes(r, base_dir)
        self.modelos = r["modelos"]
        ids = Counter()
        nomes = Counter()
        for m in self.modelos:
            rotulo = m.get("nome", "?")
            nomes[rotulo] += 1
            for k in ("nome", "pasta", "time", "raios", "torres"):
                if k not in m:
                    erros.append(f"  modelo {rotulo}: falta o campo '{k}'")
            if any(k not in m for k in ("nome", "pasta", "time", "raios", "torres")):
                continue
            if m["time"] not in self.cores:
                erros.append(f"  modelo {rotulo}: o time '{m['time']}' não tem cor em efeito.cores")
            if not m["raios"] or not all(isinstance(x, (int, float)) and x > 0 for x in m["raios"]):
                erros.append(f"  modelo {rotulo}: raios inválidos {m['raios']}")
            elif len(m["raios"]) > len(PAPEIS):
                erros.append(f"  modelo {rotulo}: no máximo {len(PAPEIS)} raios (agressão e ataque), não {m['raios']}")
            else:
                erros += self._validar_estilos_do_modelo(m)
            if not m["torres"]:
                erros.append(f"  modelo {rotulo}: nenhuma torre")
            for t in m["torres"]:
                ids[t.get("id")] += 1
                if not all(isinstance(t.get(k), (int, float)) for k in ("id", "ataque", "agressao")):
                    erros.append(f"  modelo {rotulo}: torre sem id/ataque/agressao numéricos: {t}")
            try:
                caber(self.caminho_ecm(m))
            except (ValueError, UnicodeEncodeError) as ex:
                erros.append(f"  modelo {rotulo}: {ex}")
        erros += [f"  torre {i} repetida na receita" for i, n in ids.items() if n > 1]
        erros += [f"  modelo {n} repetido na receita" for n, c in nomes.items() if c > 1]
        if erros:
            raise ReceitaTorresInvalida(erros)

    # --- caminhos
    def caminho_original(self, m):
        return f"{self.pasta_modelos}\\{norm(m['pasta'])}\\{m['nome']}.ecm"

    def caminho_ecm(self, m):
        return f"{self.apoio}\\{norm(m['pasta'])}\\{m['nome']}.ecm"

    def nome_gfx(self, time, estilo=ESTILO_LEGADO, raio=None):
        """anel_<time>.gfx no estilo legado; anel_<time>_<estilo>[_<raio>].gfx nos outros (o raio só com fade,
        porque o FadeStart/FadeEnd gravado depende dele)."""
        if estilo == ESTILO_LEGADO:
            return f"anel_{time}.gfx"
        sufixo = f"_{float(raio):g}".replace(".", "p") if self.estilos[estilo]["fade"] else ""
        return f"anel_{time}_{estilo}{sufixo}.gfx"

    def fx_ref(self, time, estilo=ESTILO_LEGADO, raio=None):
        """FxFilePath, relativo a gfx\\."""
        return self.pasta_gfx[len("gfx\\"):] + "\\" + self.nome_gfx(time, estilo, raio)

    def tex_ref(self, textura=None):
        """TexFile, relativo a gfx\\textures\\."""
        return self.pasta_tex[len("gfx\\textures\\"):] + "\\" + os.path.basename(textura or self.textura)

    # --- variantes de desenho
    def _ler_variantes(self, r, base_dir):
        """Estilos e variante ativa. Sem 'variantes' na receita, tudo é o estilo legado (como na v1.0.0)."""
        erros = []
        legado = {"textura": self.textura, "raio_linha": self.raio_linha, "mistura": "aditiva", "alfa": None,
                  "fade": None, "razao": None}
        self.estilos = {ESTILO_LEGADO: legado}
        if not r.get("variantes"):
            self.variante = {p: [ESTILO_LEGADO] for p in PAPEIS}
            return erros
        for nome, e in (r.get("estilos") or {}).items():
            if not isinstance(e, dict):
                erros.append(f"  estilo {nome}: tem de ser um objeto")
                continue
            est = dict(legado)
            if "textura" in e:
                est["textura"] = os.path.join(base_dir, e["textura"])
            if not os.path.isfile(est["textura"]):
                erros.append(f"  estilo {nome}: textura não encontrada: {est['textura']}")
            if "raio_linha" in e:
                try:
                    est["raio_linha"] = float(e["raio_linha"])
                    if est["raio_linha"] <= 0:
                        raise ValueError
                except (TypeError, ValueError):
                    erros.append(f"  estilo {nome}: raio_linha tem de ser um número positivo")
            est["mistura"] = e.get("mistura", "aditiva")
            if est["mistura"] not in MISTURAS:
                erros.append(f"  estilo {nome}: mistura '{est['mistura']}' inválida (use {', '.join(MISTURAS)})")
            if e.get("alfa") is not None:
                try:
                    if len(str(e["alfa"])) != 2:
                        raise ValueError
                    est["alfa"] = int(str(e["alfa"]), 16)
                except ValueError:
                    erros.append(f"  estilo {nome}: alfa '{e['alfa']}' inválido (2 dígitos hexadecimais)")
            if e.get("fade") is not None:
                f = e["fade"]
                if (not isinstance(f, list) or len(f) != 2 or not all(isinstance(x, (int, float)) for x in f)
                        or not 0 <= f[0] < f[1]):
                    erros.append(f"  estilo {nome}: fade {f} inválido (use [início, fim] em metros, 0 <= início < fim)")
                else:
                    est["fade"] = (float(f[0]), float(f[1]))
            if e.get("razao") is not None:
                z = e["razao"]
                if not isinstance(z, list) or len(z) != 2 or not all(isinstance(x, (int, float)) and x > 0 for x in z):
                    erros.append(f"  estilo {nome}: razao {z} inválida (use [raio de agressão, raio de ataque])")
                else:
                    est["razao"] = (float(z[0]), float(z[1]))
            if nome == ESTILO_LEGADO and est != legado:
                erros.append(f"  estilo {ESTILO_LEGADO}: tem de ser igual ao efeito (é o desenho da v1.0.0)")
                est = legado
            self.estilos[nome] = est
        self.variante_nome = nome_variante(r)
        v = r["variantes"].get(self.variante_nome)
        if not isinstance(v, dict):
            erros.append(f"  variante_ativa '{self.variante_nome}' não existe em variantes")
            self.variante = {p: [ESTILO_LEGADO] for p in PAPEIS}
            return erros
        self.variante = {}
        for p in PAPEIS:
            nomes = estilos_do_papel(v, p)
            if not nomes:
                erros.append(f"  variante {self.variante_nome}: o papel {p} não tem estilo")
                nomes = [ESTILO_LEGADO]
            for nome in nomes:
                if nome not in self.estilos:
                    erros.append(f"  variante {self.variante_nome}: o estilo '{nome}' do papel {p} não existe em estilos")
            self.variante[p] = [n if n in self.estilos else ESTILO_LEGADO for n in nomes]
        return erros

    def _validar_estilos_do_modelo(self, m):
        erros = []
        for i in range(len(m["raios"])):
            for nome in self.variante[PAPEIS[i]]:
                est = self.estilos[nome]
                if est["razao"] is None:
                    continue
                a, b = est["razao"]
                if len(m["raios"]) != 2 or abs(m["raios"][0] / m["raios"][1] - a / b) > 1e-6:
                    erros.append(f"  modelo {m.get('nome', '?')}: o estilo {nome} só serve para raios "
                                 f"na razão {a:g}/{b:g}; o modelo tem {m['raios']}")
        return erros

    def camadas(self, m):
        """[(estilo, raio)] do modelo na variante ativa, na ordem de desenho (camadas de cada raio em sequência)."""
        return [(estilo, raio) for i, raio in enumerate(m["raios"]) for estilo in self.variante[PAPEIS[i]]]

    def eventos(self, m):
        """[(FxFilePath, GfxScale)] do modelo na variante ativa."""
        return [(self.fx_ref(m["time"], estilo, raio), float(raio) / self.estilos[estilo]["raio_linha"])
                for estilo, raio in self.camadas(m)]

    def soltos(self):
        """{caminho relativo à pasta do jogo: bytes}: os .gfx e as texturas que a variante ativa usa."""
        out, texturas = {}, set()
        for m in self.modelos:
            for estilo, raio in self.camadas(m):
                nome = f"{self.pasta_gfx}\\{self.nome_gfx(m['time'], estilo, raio)}"
                if nome not in out:
                    out[nome] = self.gfx(m["time"], estilo, raio)
                texturas.add(self.estilos[estilo]["textura"])
        for tex in sorted(texturas):
            out[f"{self.pasta_tex}\\{os.path.basename(tex)}"] = open(tex, "rb").read()
        return dict(sorted(out.items()))

    # --- efeito
    def _validar_gfx(self, txt):
        erros = []
        t = txt.decode("gbk", "replace")
        v = re.search(r"^MOXTVersion: (\d+)", t, re.M)
        if not v:
            erros.append("sem MOXTVersion")
        elif int(v[1]) > VERSAO_GFX_MAX:
            erros.append(f"MOXTVersion {v[1]}: o ElementClient.exe só lê até a {VERSAO_GFX_MAX}")
        if re.findall(r"^GFXELEMENTCOUNT: (\d+)", t, re.M) != ["1"]:
            erros.append("tem de ter um único elemento (GFXELEMENTCOUNT: 1)")
        if len(re.findall(r"^Color: -?\d+", t, re.M)) != 1:
            erros.append("tem de ter exatamente uma linha 'Color:'")
        tex = re.findall(r"^TexFile: (.*?)\r?$", t, re.M)
        if [norm(x) for x in tex] != [norm(self.tex_ref())]:
            erros.append(f"TexFile {tex} não cita a textura da receita ({self.tex_ref()})")
        for campo in CAMPOS_ESTILO_GFX:
            if len(re.findall(rf"^{campo}: ", t, re.M)) != 1:
                erros.append(f"tem de ter exatamente uma linha '{campo}:'")
        return erros

    def gfx_do_time(self, time):
        novo, n = re.subn(rb"^Color: -?\d+", f"Color: {self.cores[time]}".encode(), self.modelo_txt,
                          count=1, flags=re.M)
        assert n == 1
        return novo

    def gfx(self, time, estilo=ESTILO_LEGADO, raio=None):
        """O modelo com a cor do time e, fora do estilo legado, a textura, a mistura e o fade do estilo."""
        if estilo == ESTILO_LEGADO:
            return self.gfx_do_time(time)
        est = self.estilos[estilo]
        cor = self.cores[time] & 0xFFFFFFFF
        if est["alfa"] is not None:
            cor = (est["alfa"] << 24) | (cor & 0x00FFFFFF)
        cor = cor - (1 << 32) if cor & 0x80000000 else cor
        src, dst = MISTURAS[est["mistura"]]
        trocas = [("Color", str(cor)), ("TexFile", self.tex_ref(est["textura"])),
                  ("SrcBlend", str(src)), ("DestBlend", str(dst))]
        if est["fade"]:
            ini, fim = float(raio) + est["fade"][0], float(raio) + est["fade"][1]
            if FADE_DIVIDIR_POR_ESCALA:
                escala = float(raio) / est["raio_linha"]
                ini, fim = ini / escala, fim / escala
            trocas += [("FadeByDist", "1"), ("FadeStart", f"{ini:.6f}"), ("FadeEnd", f"{fim:.6f}")]
        return trocar_campos_gfx(self.modelo_txt, trocas)


# ================================================================ elements.data

def localizar(dados, rec):
    """{id: (offset do registro, modelo)} das torres da receita. Lista de erros se algo não bater."""
    erros, achados = [], {}
    baixo = bytes(dados).lower()
    for m in rec.modelos:
        esperado = {t["id"]: t for t in m["torres"]}
        agulha = rec.caminho_original(m).encode("gbk").lower() + b"\0"
        vistos = Counter()
        ini = 0
        while (p := baixo.find(agulha, ini)) >= 0:
            ini = p + 1
            reg = p - M_MODELO
            if reg < 0:
                continue
            rid = struct.unpack_from("<I", dados, reg + M_ID)[0]
            if rid not in esperado:
                continue
            vistos[rid] += 1
            achados[rid] = (reg, m)
        for rid, t in esperado.items():
            if vistos[rid] == 0:
                erros.append(f"  torre {rid}: não encontrada com o modelo original {rec.caminho_original(m)} "
                             "(o servidor pode ter mudado o modelo ou removido a torre)")
                achados.pop(rid, None)
                continue
            if vistos[rid] > 1:
                erros.append(f"  torre {rid}: {vistos[rid]} registros com o mesmo id e modelo")
                achados.pop(rid, None)
                continue
            reg = achados[rid][0]
            ataque = struct.unpack_from("<f", dados, reg + M_ATAQUE)[0]
            agressao = struct.unpack_from("<f", dados, reg + M_AGRESSAO)[0]
            if abs(ataque - t["ataque"]) > 1e-3 or abs(agressao - t["agressao"]) > 1e-3:
                erros.append(f"  torre {rid}: alcance no elements.data é ataque {ataque:g} / agressão {agressao:g}; "
                             f"a receita espera {t['ataque']:g} / {t['agressao']:g}")
    return achados, erros


# ================================================================ .ecm e cópias dos modelos

def _trocar_campo(dados, campo, valor):
    padrao = re.compile(campo.encode() + rb": [^\r\n]*")
    novo, n = padrao.subn(lambda _: campo.encode() + b": " + valor.encode("gbk"), dados, count=1)
    if n != 1:
        raise ValueError(f"campo {campo} não encontrado")
    return novo


def ecm_com_aneis(original, eventos):
    """eventos: [(FxFilePath, GfxScale)]. Os blocos entram logo depois de ComActCount; o resto fica igual."""
    nl = b"\r\n" if b"\r\n" in original else b"\n"
    m = re.search(rb"CoGfxNum: (\d+)\r?\n", original)
    a = re.search(rb"ComActCount: \d+\r?\n", original)
    if not m or not a or m.start() > a.start():
        raise ValueError("campos CoGfxNum/ComActCount não encontrados na ordem esperada")
    blocos = b""
    for fx, escala in eventos:
        linhas = ["EventType: 100", "StartTime: 0", "TimeSpan: -1", "Once: 0", f"FxFilePath: {fx}", "HookName: ",
                  "HookOffset: 0.000000, 0.000000, 0.000000", "HookYaw: 0.000000", "HookPitch: 0.000000",
                  "HookRot: 0.000000", "BindParent: 1", "FadeOut: 1", "UseModelAlpha: 0",
                  f"GfxScale: {escala:.6f}", "GfxSpeed: 1.000000", "GfxParamCount: 0"]
        blocos += b"".join(s.encode("gbk") + nl for s in linhas)
    novo = original[:a.end()] + blocos + original[a.end():]
    return novo.replace(m.group(0), f"CoGfxNum: {int(m.group(1)) + len(eventos)}".encode() + nl, 1)


def gerar_ecm(rec, m, original):
    if not re.search(rb"^MOXTVersion: 21\r?$", original, re.M):
        raise ValueError("o .ecm original não é MOXTVersion 21 (o formato testado)")
    smd = re.search(rb"SkinModelPath: ([^\r\n]*)", original)
    if not smd:
        raise ValueError("SkinModelPath não encontrado")
    pasta = f"{rec.apoio}\\{norm(m['pasta'])}"
    nome_smd = smd.group(1).decode("gbk").replace("/", "\\").split("\\")[-1].lower()
    novo = ecm_com_aneis(original, rec.eventos(m))
    novo = _trocar_campo(novo, "SkinModelPath", f"{pasta}\\{nome_smd}")
    # o skin do próprio modelo: os azuis originais de nível 1 e 2 citam o skin vermelho (aprovado nos testes)
    return _trocar_campo(novo, "AddiSkinPath", f"{pasta}\\{m['nome']}.ski")


def arquivos_dos_modelos(rec, models):
    """{caminho no pacote de apoio: bytes}: a pasta de cada nível, sem .ecm e sem skins de variantes."""
    out = {}
    nomes = models.names()
    por_pasta = {}
    for m in rec.modelos:
        por_pasta.setdefault(norm(m["pasta"]), set()).add(m["nome"].lower())
    for pasta, modelos in sorted(por_pasta.items()):
        prefixo = f"{rec.pasta_modelos}\\{pasta}\\"
        achou = False
        for n in sorted(nomes):
            if not n.startswith(prefixo):
                continue
            achou = True
            resto = n[len(prefixo):]
            base = os.path.basename(resto)
            if base.endswith(".ecm"):
                continue
            tronco = os.path.splitext(base)[0]
            if base.endswith(".ski") and any(tronco.startswith(x) and tronco != x for x in modelos):
                continue  # skin de variante (ex.: 箭塔红一级1.ski, 箭塔红二级_07生存_小.ski)
            out[f"{rec.apoio}\\{pasta}\\{resto}"] = models.read_name(n)
        if not achou:
            raise ValueError(f"pasta {prefixo} não encontrada no models.pck")
    return out


# ================================================================ plano completo

class Plano:
    """Tudo o que a receita ativa produz: trocas no elements.data, entradas do pacote de apoio e soltos."""

    def __init__(self, rec, trocas, ecms, copias, soltos):
        self.rec = rec
        self.trocas = trocas      # [(id, offset do campo, antigo, novo)]
        self.ecms = ecms          # {caminho no pacote: bytes}
        self.copias = copias      # {caminho no pacote: bytes}
        self.soltos = soltos      # {caminho relativo à pasta do jogo: bytes}

    @property
    def entradas_apoio(self):
        return {**self.copias, **self.ecms}

    def faixas(self):
        """[(início, fim)] dos bytes que podem mudar no elements.data."""
        return sorted((off, off + CAMPO) for _id, off, _a, _n in self.trocas)

    def resumo(self, base_apoio=None):
        return {
            "receita": receita_normalizada(self.rec.r),
            "torres": [{"id": i, "modelo": n} for i, _o, _a, n in sorted(self.trocas)],
            "ecm": {k: sha256(v) for k, v in sorted(self.ecms.items())},
            "soltos": {k: sha256(v) for k, v in sorted(self.soltos.items())},
            "apoio_base_sha256": base_apoio,
        }


def planejar(dados_elements, pasta_pcks, r, base_dir=AQUI):
    """Valida a receita inteira e devolve o Plano. ReceitaTorresInvalida com todos os erros se algo falhar."""
    rec = Receita(r, base_dir)
    erros = []
    achados, e = localizar(dados_elements, rec)
    erros += e
    ecms, copias = {}, {}
    p_models = os.path.join(pasta_pcks, "models.pck")
    try:
        models = abrir_leitura(p_models)
    except (OSError, PckError, struct.error) as ex:
        raise ReceitaTorresInvalida(erros + [f"  não consegui abrir {p_models} ({ex})"])
    try:
        for m in rec.modelos:
            orig = rec.caminho_original(m)
            if models.find(orig) is None:
                erros.append(f"  modelo {m['nome']}: {orig} não existe no models.pck")
                continue
            try:
                ecms[rec.caminho_ecm(m)] = gerar_ecm(rec, m, models.read_name(orig))
            except (ValueError, UnicodeEncodeError) as ex:
                erros.append(f"  modelo {m['nome']}: {ex}")
        try:
            copias = arquivos_dos_modelos(rec, models)
        except ValueError as ex:
            erros.append(f"  {ex}")
    finally:
        models.close()
    for nome in list(ecms) + list(copias):
        try:
            caber(nome, 260)
        except (ValueError, UnicodeEncodeError) as ex:
            erros.append(f"  entrada do pacote de apoio: {ex}")
    if erros:
        raise ReceitaTorresInvalida(erros)
    trocas = [(rid, reg + M_MODELO,
               bytes(dados_elements[reg + M_MODELO:reg + M_MODELO + CAMPO]).split(b"\0")[0].decode("gbk", "replace"),
               rec.caminho_ecm(m))
              for rid, (reg, m) in sorted(achados.items())]
    try:
        soltos = rec.soltos()
    except ValueError as ex:
        raise ReceitaTorresInvalida([f"  efeito: {ex}"])
    return Plano(rec, trocas, ecms, copias, soltos)


def aplicar(d, plano):
    """Grava os 128 bytes do file_model de cada torre em d (bytearray)."""
    for _rid, off, _antigo, novo in plano.trocas:
        b = caber(novo)
        d[off:off + CAMPO] = b + b"\0" * (CAMPO - len(b))


def conferir_trocas(dados, plano):
    for rid, off, _a, novo in plano.trocas:
        if bytes(dados[off:off + CAMPO]).split(b"\0")[0].decode("gbk") != novo:
            raise ValueError(f"verificação falhou na torre {rid}")


def gravar_pacote_apoio(destino, base_path, plano, extras=None):
    """destino = base + entradas novas (as das torres + as das receitas extras). Confere que as entradas da
    base ficaram iguais."""
    base = abrir_leitura(base_path)
    try:
        novos = dict(plano.entradas_apoio)
        for n, d in (extras or {}).items():
            if n in novos:
                raise ValueError(f"pacote de apoio: entrada repetida entre as torres e os extras: {n}")
            novos[n] = d
        gravar_com_trocas(destino, base, {}, [(n.encode("gbk"), d) for n, d in sorted(novos.items())])
        g = abrir_leitura(destino)
        try:
            if len(g.entries) != len(base.entries) + len(novos):
                raise ValueError("pacote de apoio: número de entradas não confere")
            for e in base.entries:
                if g.read_name(base.name(e)) != base.read(e):
                    raise ValueError(f"pacote de apoio: entrada original mudou: {base.name(e)}")
            for n, d in novos.items():
                if g.read_name(n) != d:
                    raise ValueError(f"pacote de apoio: entrada nova não confere: {n}")
        finally:
            g.close()
    finally:
        base.close()
