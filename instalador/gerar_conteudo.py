"""Gera o conteúdo do instalador: só o que a versão publicada tem de diferente do cliente do servidor.

    python gerar_conteudo.py --versao v1.1.0 [--servidor PASTA] [--saida PASTA] [--edicao publica]

Compara o conteúdo de cada entrada (não só o tamanho). O interfaces.pck também vai por diferenças, com a lista do que
a versão tira (tema\\interfaces.pck.rem).
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import zlib

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
PROJETO = os.path.dirname(AQUI)
REGISTRO_INTERFACES = os.path.join(AQUI, "interfaces_conhecidas.json")
sys.path.insert(0, os.path.join(AQUI, "motor"))
sys.path.insert(0, PROJETO)  # yakuza-pw (projeto.py)
import _base  # noqa: E402,F401
import projeto as PJ  # noqa: E402
import camadas as C  # noqa: E402
import conteudo as CT  # noqa: E402
import estado as E  # noqa: E402
import modulos as M  # noqa: E402

SERVIDOR = r"C:\The Classic Games - Default\The Classic PW 1.2.6"
DELTA = ("surfaces.pck", "gfx.pck", "trees.pck", "interfaces.pck")
# pacotes em que a camada do tema também tira da tabela o que a versão não tem
COM_REMOCOES = ("interfaces.pck",)
# Nome e texto de cada efeito do gfx.pck na tela de opções (id = 'feature' do efeitos.json do tema), na ordem da tela.
EFEITOS = {"atordoamento": ("Atordoamento", "Bem visível no alvo."),
           "bolhas_sacerdote": ("Bolhas do sacerdote", "Mostra o alcance das bolhas."),
           "catapulta": ("Catapulta", "Faixa de luz que marca as catapultas.")}
# Features que só repõem o conteúdo do servidor (desfazem o que veio com a versão base): não há o que instalar.
EFEITOS_ORIGINAIS = ("voo_coelho_original",)
LIMITE_BASE = 0.02  # acima disto a base do jogador é considerada estranha (medido: ver DOCUMENTACAO.md)


def diferencas(path_versao, path_servidor):
    """(itens mudados/novos, contagens). item: (nome, nome_bruto, tamanho, gravado, offset_na_versao, sha1)."""
    itens, r = [], {"iguais": 0, "mudados": 0, "novos": 0, "so_no_servidor": 0}
    with open(path_versao, "rb") as fv, open(path_servidor, "rb") as fs:
        tv, ts = C.Tabela(fv), C.Tabela(fs)
        for nome, i in tv.indice.items():
            e = tv.entradas[i]
            off, tam, grav = C.Tabela.campos(e)
            dv = C.ler_entrada(fv, tv, nome)
            if nome in ts.indice:
                if C.ler_entrada(fs, ts, nome) == dv and C.Tabela.campos(ts.entradas[ts.indice[nome]])[1] == tam:
                    r["iguais"] += 1
                    continue
                r["mudados"] += 1
            else:
                r["novos"] += 1
            itens.append((nome, bytes(e[:260]).split(b"\0")[0], tam, grav, off, hashlib.sha1(dv).hexdigest()))
        r["so_no_servidor"] = sum(1 for n in ts.indice if n not in tv.indice)
        r["nomes_so_no_servidor"] = sorted(n for n in ts.indice if n not in tv.indice)
        man = CT.gerar_manifesto(ts.nomes_e_tamanhos())
    return itens, r, man


def efeitos_do_tema():
    """[{id, nome, texto, arquivos: [nome no pacote, em minúsculas]}] pelo efeitos.json do tema, sem EFEITOS_ORIGINAIS."""
    d = E.ler_json(os.path.join(PROJETO, "tema_yakuza", "efeitos", "efeitos.json"))
    por = {}
    for a in d["arquivos"]:
        por.setdefault(a["feature"], []).append(a["caminho"].lower())
    conhecidos = set(EFEITOS) | set(EFEITOS_ORIGINAIS)
    if set(por) != conhecidos:
        raise SystemExit(f"Os efeitos do tema mudaram ({', '.join(sorted(set(por) ^ conhecidos))}): atualize EFEITOS. Nada foi gerado.")
    return [{"id": k, "nome": n, "texto": t, "arquivos": sorted(por[k])} for k, (n, t) in EFEITOS.items()]


def so_dos_efeitos(itens, efeitos, path_servidor):
    """Itens do gfx.pck que são de um efeito. Os outros têm de ter o mesmo conteúdo do servidor (só gravados de outro jeito)."""
    donos = {n: e["id"] for e in efeitos for n in e["arquivos"]}
    with open(path_servidor, "rb") as fs:
        ts = C.Tabela(fs)
        for nome, _b, _t, _g, _o, sha in itens:
            if nome not in donos and (nome not in ts.indice or hashlib.sha1(C.ler_entrada(fs, ts, nome)).hexdigest() != sha):
                raise SystemExit(f"gfx.pck: {nome} é diferente do servidor e não é de nenhum efeito. Nada foi gerado.")
    ficam = [i for i in itens if i[0] in donos]
    faltam = sorted(set(donos) - {i[0] for i in ficam})
    if faltam:
        raise SystemExit(f"gfx.pck: entradas dos efeitos iguais às do servidor ou ausentes: {', '.join(faltam)}. Nada foi gerado.")
    return ficam


def _moldura(map_xml):
    """Largura da moldura (controle cover) de um map.xml; None se não houver."""
    tag = re.search(r'<IMAGEPICTURE\s+Name="cover"[^>]*>', map_xml.decode("utf-16"))
    m = tag and re.search(r'\sWidth="(\d+)"', tag.group(0))
    return int(m.group(1)) if m else None


ESCOLHAS_ANEIS = {30: slice(0, 1), 35: slice(1, 2), 2: slice(0, 2)}  # valor da opção -> raios das torres de nível 1


def opcoes_do_jogo(servidor):
    """Receitas enxutas (sem notas) das três bestas e dos anéis, com as entradas do shaders.pck e os soltos das duas escolhas.

    Gera com o skins_armas.py e o torres.py do tema, sobre o cliente do servidor (só leitura). Nada de recurso extra."""
    import copy
    import skins_armas as SA
    import torres as TR
    with open(os.path.join(servidor, "data", "elements.data"), "rb") as f:
        dados = f.read()
    el = SA.Elementos(dados=dados)
    pacotes = SA.Pacotes(servidor)
    skins = []
    try:
        for s in SA.ler_receita(SA.RECEITA_PUBLICA):
            alvo, org, mud = SA.planejar(el, pacotes, s)
            skins.append({"alvo": alvo.id, "nome": alvo.nome, "visual": org.nome,
                          "origem": {"id": org.id, "nome": org.nome, "dir": org.dir, "esq": org.esq, "chao": org.chao},
                          "campos": [[off - alvo.off, tipo, antes, depois] for _d, off, tipo, antes, depois in mud]})
    finally:
        pacotes.fechar()
    r = TR.ler_receita()
    if not TR.ativa(r):
        raise SystemExit("A receita dos anéis está inativa.")
    torres, entradas, soltos = None, {}, {}
    # escolhas dos anéis: nas torres de nível 1 (raios 30 e 35), só o de 30, só o de 35 ou os dois; as outras não mudam
    for n, corte in ESCOLHAS_ANEIS.items():
        rn = copy.deepcopy(r)
        for m in rn["modelos"]:
            if len(m["raios"]) == 2:
                m["raios"] = m["raios"][corte]
        plano = TR.planejar(dados, servidor, rn)
        por_id = {t["id"]: (m, t) for m in plano.rec.modelos for t in m["torres"]}
        lista = [{"id": i, "modelo": plano.rec.caminho_original(por_id[i][0]), "novo": novo,
                  "ataque": float(por_id[i][1]["ataque"]), "agressao": float(por_id[i][1]["agressao"])}
                 for i, _off, _antes, novo in plano.trocas]
        if torres is not None and lista != torres:
            raise SystemExit("As torres mudam com a escolha dos anéis; não era esperado.")
        torres = lista
        entradas[n], soltos[n] = plano.entradas_apoio, plano.soltos
    return {"skins": skins, "torres": torres, "entradas": entradas, "soltos": soltos}


def _gravar_opcoes(saida, o, servidor, log):
    for d in ("aneis", os.path.join("aneis", "soltos"), "bestas"):
        os.makedirs(os.path.join(saida, d))
    posicoes, pos = {}, 0
    with open(os.path.join(saida, "aneis", "shaders.dados"), "wb") as fd:
        for n, ents in sorted(o["entradas"].items()):
            indice = []
            for nome in sorted(ents):
                dados = ents[nome]
                sha = hashlib.sha1(dados).hexdigest()
                if sha not in posicoes:
                    comp = zlib.compress(dados, 9)
                    comp = comp if len(comp) < len(dados) else bytes(dados)
                    fd.write(comp)
                    posicoes[sha] = (pos, len(comp))
                    pos += len(comp)
                off, grav = posicoes[sha]
                indice.append([nome.encode("gbk").hex(), len(dados), grav, off, sha])
            with open(os.path.join(saida, "aneis", f"{n}.idx"), "wb") as f:
                f.write(zlib.compress(json.dumps(indice, separators=(",", ":")).encode(), 9))
    rec = {"torres": o["torres"], "soltos": {}}
    arqs = {}
    for n, fs in o["soltos"].items():
        rec["soltos"][str(n)] = {}
        for rel, dados in sorted(fs.items()):
            nome = f"aneis/soltos/{hashlib.sha256(dados).hexdigest()[:16]}"
            arqs[nome] = dados
            rec["soltos"][str(n)][rel] = nome
    for nome, dados in arqs.items():
        with open(os.path.join(saida, *nome.split("/")), "wb") as f:
            f.write(dados)
    for nome, d in (("aneis/receita.json", rec), ("bestas/receita.json", {"skins": o["skins"]})):
        with open(os.path.join(saida, *nome.split("/")), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(saida, "base", "shaders.pck.man"), "wb") as f:
        f.write(CT.gerar_manifesto(C.abrir_tabela(os.path.join(servidor, "shaders.pck")).nomes_e_tamanhos()))
    log(f"  anéis: {len(o['torres'])} torres, {', '.join(f'{len(o['entradas'][n])} entradas e {len(o['soltos'][n])} soltos ({n})' for n in o['entradas'])}; "
        f"{pos / 1e6:.2f} MB; bestas: {', '.join(s['nome'] for s in o['skins'])}")


def interfaces_no_disco(distribuicao):
    """{assinatura do interfaces.pck: versão} das versões que estão em distribuicao (a mais antiga, em ordem de nome)."""
    r = {}
    for v in sorted(os.listdir(distribuicao)):
        arq = os.path.join(distribuicao, v, "interfaces.pck")
        if os.path.isfile(arq):
            r.setdefault(CT.assinatura_interfaces(C.abrir_tabela(arq)), v)
    return r


def ler_registro_interfaces(registro=None):
    registro = registro or REGISTRO_INTERFACES
    if not os.path.isfile(registro):
        return {}
    with open(registro, encoding="utf-8") as f:
        return json.load(f)["assinaturas"]


def interfaces_conhecidas(distribuicao, registro=None):
    """{assinatura do interfaces.pck: versão} das versões publicadas: reconhece a interface já instalada. Soma o
    registro fixo (versões cujos pacotes já saíram do disco) ao que está em distribuicao; o registro vence, para a
    mesma assinatura continuar apontando para a mesma versão de antes."""
    r = dict(ler_registro_interfaces(registro))
    for assinatura, v in interfaces_no_disco(distribuicao).items():
        r.setdefault(assinatura, v)
    return r


def atualizar_registro_interfaces(distribuicao, registro=None):
    """Grava no registro fixo as assinaturas de todas as versões conhecidas (registro + disco). Rode antes de tirar
    versões da distribuicao."""
    registro = registro or REGISTRO_INTERFACES
    r = interfaces_conhecidas(distribuicao, registro)
    dados = {"nota": "Assinaturas do interfaces.pck de cada versão publicada (gerar_conteudo.py). Mantém o "
                     "reconhecimento das versões cujos pacotes saíram do disco; não apague entradas.",
             "assinaturas": dict(sorted(r.items(), key=lambda kv: (kv[1], kv[0])))}
    with open(registro, "w", encoding="utf-8", newline="\n") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return r


def gerar(versao_dir, servidor, saida, edicao="publica", versao=None, minimapas=None, log=print, opcoes_jogo=None, efeitos=None,
          visual=None):
    """minimapas: {tamanho: {"map.xml": bytes, "minimapdir.tga": bytes}} (compacto e original).
    visual: pasta com visual.json e as texturas dos estilos (visual_do_tema); sem ela, o módulo visual fica de fora.
    opcoes_jogo: anéis e bestas (opcoes_do_jogo); sem elas, os módulos ficam de fora.
    efeitos: efeitos_do_tema(); sem eles, o gfx.pck é um efeito só, com todas as entradas."""
    versao = versao or os.path.basename(versao_dir)
    if os.path.isdir(saida):
        shutil.rmtree(saida)
    for d in ("tema", "base", "minimapa", "gfx"):
        os.makedirs(os.path.join(saida, d))
    mods = [m for m in M.da_edicao(edicao) if (opcoes_jogo or m.id not in ("aneis", "bestas", "skins_avancadas")) and (visual or m.id != "visual")]
    rel, base = {}, {}
    for nome in DELTA:
        pv, ps = os.path.join(versao_dir, nome), os.path.join(servidor, nome)
        itens, r, man = diferencas(pv, ps)
        if nome == "gfx.pck":
            if efeitos is None:
                efeitos = [{"id": "todos", "nome": "Efeitos visuais", "texto": "", "arquivos": [i[0] for i in itens]}]
            itens = so_dos_efeitos(itens, efeitos, ps)
            brutos = {i[0]: i[1].hex() for i in itens}
            E.gravar_json(os.path.join(saida, "gfx", "efeitos.json"),
                          {"efeitos": [dict(e, arquivos=sorted(brutos[n] for n in e["arquivos"])) for e in efeitos]})
            r["levados"] = len(itens)
        indice, pos = [], 0
        with open(pv, "rb") as fv, open(os.path.join(saida, "tema", nome + ".dados"), "wb") as fd:
            for _n, bruto, tam, grav, off, sha in itens:
                fv.seek(off)
                fd.write(fv.read(grav))
                indice.append([bruto.hex(), tam, grav, pos, sha])
                pos += grav
        with open(os.path.join(saida, "tema", nome + ".idx"), "wb") as f:
            f.write(zlib.compress(json.dumps(indice, separators=(",", ":")).encode(), 9))
        with open(os.path.join(saida, "base", nome + ".man"), "wb") as f:
            f.write(man)
        so_srv = r.pop("nomes_so_no_servidor")
        if nome in COM_REMOCOES and so_srv:
            with open(os.path.join(saida, "tema", nome + ".rem"), "wb") as f:
                f.write(zlib.compress(json.dumps(so_srv, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9))
        base[nome] = {"tamanho": os.path.getsize(ps)}
        rel[nome] = dict(r, bytes=pos)
        log(f"  {nome}: {r['iguais']} iguais, {r['mudados']} mudados, {r['novos']} novos, "
            f"{r['so_no_servidor']} só no servidor; {pos / 1e6:.1f} MB")
    for tam, arqs in (minimapas or {}).items():
        os.makedirs(os.path.join(saida, "minimapa", tam))
        for n, dados in arqs.items():
            with open(os.path.join(saida, "minimapa", tam, n), "wb") as f:
                f.write(dados)
    if opcoes_jogo:
        _gravar_opcoes(saida, opcoes_jogo, servidor, log)
    if visual:
        _copiar_visual(visual, os.path.join(saida, "visual"), log)
    # o tamanho que já vem nos pacotes da versão é a base; os outros entram como opção
    base_mini = next((t for t in M.MINIMAPAS if t not in (minimapas or {})), None) if minimapas else "grande"
    if base_mini is None or len(minimapas or {}) not in (0, len(M.MINIMAPAS) - 1):
        raise SystemExit("Os tamanhos do minimapa não batem com a versão (falta ou sobra tamanho).")
    molduras = {t: _moldura(a["map.xml"]) for t, a in (minimapas or {}).items()}
    with open(os.path.join(versao_dir, "interfaces.pck"), "rb") as f:
        molduras[base_mini] = _moldura(C.ler_entrada(f, C.Tabela(f), "interfaces\\map.xml"))
    with open(os.path.join(servidor, "data", "elements.data"), "rb") as f:
        elements_versao = f.read(4).hex()
    opcoes = M.opcoes_dos(mods)
    opcoes["gfx"].update(valores=[e["id"] for e in efeitos])
    if opcoes_jogo:
        opcoes["bestas"].update(valores=[s["alvo"] for s in opcoes_jogo["skins"]])
    if minimapas is None:  # prova: só o tamanho do tema
        opcoes["minimapa"].update(valores=["grande"], padrao="grande")
    arquivos = {}
    for raiz, _d, fs in os.walk(saida):
        for n in sorted(fs):
            p = os.path.join(raiz, n)
            arquivos[os.path.relpath(p, saida).replace(os.sep, "/")] = {"tamanho": os.path.getsize(p),
                                                                       "sha256": E.sha_arquivo(p)}
    ident = hashlib.sha256(json.dumps([versao, edicao, [m.id for m in mods], opcoes, arquivos], sort_keys=True,
                                      ensure_ascii=False).encode("utf-8")).hexdigest()
    info = {"formato": CT.FORMATO, "id": ident, "versao": versao, "edicao": edicao,
            "gerado_em": datetime.datetime.now().isoformat(timespec="seconds"),
            "modulos": [m.id for m in mods], "opcoes": opcoes, "elements_versao": elements_versao,
            "limite_base": LIMITE_BASE, "interfaces_conhecidas": interfaces_conhecidas(os.path.dirname(versao_dir)), "base": base, "minimapas": molduras,
            "minimapa_base": base_mini, "diferencas": rel, "arquivos": arquivos}
    E.gravar_json(os.path.join(saida, "conteudo.json"), info)
    total = sum(a["tamanho"] for a in arquivos.values())
    log(f"  total do conteúdo: {total / 1e6:.1f} MB")
    return info


def _copiar_visual(origem, destino, log):
    """Texturas dos estilos (só as fora do padrão) e o visual.json, conferidos por SHA-256 e contra as opções do módulo."""
    man = E.ler_json(os.path.join(origem, "visual.json"))
    faltam = []
    for opcao, painel in M.Visual.PAINEIS.items():
        op = M.Visual.opcoes[opcao]
        estilos = man["paineis"].get(painel, {}).get("estilos", {})
        faltam += [f"{painel}/{v}" for v in op["valores"] if v != op["padrao"] and v not in estilos]
    if faltam:
        raise SystemExit("Faltam texturas do visual: " + ", ".join(faltam) + " (rode tema_yakuza\\visual.py).")
    os.makedirs(destino)
    n = 0
    for painel, item in man["paineis"].items():
        for estilo, e in item["estilos"].items():
            if not e["arquivos"] or not set(e["arquivos"]) <= set(item["caminhos"]):
                raise SystemExit(f"{painel}/{estilo}: arquivos diferentes dos do painel no visual.json.")
            for d in e["arquivos"].values():
                src = os.path.join(origem, d["arquivo"])
                if E.sha_arquivo(src) != d["sha256"]:
                    raise SystemExit(f"{src} não confere com o visual.json.")
                dst = os.path.join(destino, d["arquivo"])
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst)
                n += 1
    E.gravar_json(os.path.join(destino, "visual.json"), man)
    log(f"  visual: {n} texturas de estilos")


def visual_do_tema(destino):
    """Gera as texturas dos estilos aprovados (tema_yakuza\\visual.py; só lê os pacotes) em destino."""
    sys.path.insert(0, os.path.join(PROJETO, "tema_yakuza"))
    import visual as V
    if os.path.isdir(destino):
        shutil.rmtree(destino)
    V.gerar(destino)
    return destino


def minimapa_base(versao_dir):
    """Tamanho do minimapa que já vem nos pacotes da versão (os avulsos): versao.json -> minimapa.avulsos."""
    meta = os.path.join(versao_dir, "versao.json")
    return (E.ler_json(meta).get("minimapa") or {}).get("avulsos", "grande") if os.path.isfile(meta) else "grande"


def minimapas_do_tema(versao_dir):
    """Os tamanhos que não vêm nos pacotes da versão, derivados do grande do tema (tema_yakuza.py; só leitura).

    Versão com o grande nos pacotes: compacto e original. Versão com outro tamanho nos avulsos: o grande guardado em
    minimapa_grande\\ (conferido pelo versao.json) e os derivados dele, menos o da base, que ainda é conferido contra o
    dos pacotes da versão."""
    sys.path.insert(0, os.path.join(PROJETO, "tema_yakuza"))
    import tema_yakuza as TY
    from pck import Pck
    base = minimapa_base(versao_dir)
    with Pck(os.path.join(versao_dir, "interfaces.pck")) as i, Pck(os.path.join(versao_dir, "surfaces.pck")) as s:
        if base == "grande":
            return TY.gerar_tamanhos_minimapa(i, s)
        nos_pacotes = {"map.xml": i.read_name(TY.TEMA["minimapa_tamanhos"]["arquivo"]),
                       "minimapdir.tga": s.read_name(TY.TEMA["direcoes_minimapa"]["arquivo"])}
    meta = E.ler_json(os.path.join(versao_dir, "versao.json"))["minimapa"]["grande"]
    grande = {}
    for nome, d in meta.items():
        with open(os.path.join(versao_dir, "minimapa_grande", nome), "rb") as f:
            grande[nome] = f.read()
        if hashlib.sha256(grande[nome]).hexdigest() != d["sha256"]:
            raise SystemExit(f"minimapa_grande\\{nome} da versão não confere com o versao.json.")
    r = TY.tamanhos_do_minimapa(grande["map.xml"], grande["minimapdir.tga"])
    if r.pop(base) != nos_pacotes:
        raise SystemExit(f"O minimapa {base} dos pacotes da versão não é o derivado do grande guardado.")
    r["grande"] = grande
    return r


def conferir_sincronizada(versao_dir, servidor):
    """A versão tem de estar sincronizada com este servidor; senão uma entrada desatualizada iria como personalização."""
    sys.path.insert(0, os.path.join(PROJETO, "tema_yakuza"))
    import tema_yakuza as TY
    m = TY.Montagem(servidor)
    try:
        ass = m.camada_servidor()
    finally:
        m.fechar()
    meta = E.ler_json(os.path.join(versao_dir, "versao.json"))
    if (meta.get("servidor") or {}).get("assinatura") != ass:
        raise SystemExit(f"{os.path.basename(versao_dir)} não está sincronizada com {servidor}. "
                         "Rode 'tema_yakuza.py sincronizar' antes. Nada foi gerado.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--versao", required=True)
    ap.add_argument("--servidor", default=SERVIDOR)
    ap.add_argument("--saida", default=os.path.join(PJ.SAIDA_INSTALADOR, "conteudo"))
    ap.add_argument("--edicao", default="publica")
    a = ap.parse_args()
    d = os.path.join(PJ.DIST_PUBLICA, a.versao)
    conferir_sincronizada(d, a.servidor)
    gerar(d, a.servidor, a.saida, a.edicao, minimapas=minimapas_do_tema(d), opcoes_jogo=opcoes_do_jogo(a.servidor),
          efeitos=efeitos_do_tema(), visual=visual_do_tema(os.path.join(os.path.dirname(a.saida), "visual")))


if __name__ == "__main__":
    main()
