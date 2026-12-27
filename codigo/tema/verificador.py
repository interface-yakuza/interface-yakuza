"""Verificador do servidor: depois de uma atualização do servidor, diz se basta reinstalar ou se é preciso versão nova.

    python -m codigo.tema.tema_yakuza verificar-servidor [--origem PASTA]

Só lê a instalação original do servidor (padrão: caminhos.elements_oficial) e compara com o que a última versão
publicada espera. Vereditos (o mais grave vale; o relatório lista todos os motivos):
    nada_mudou        0   os pacotes do servidor batem com os manifestos da versão
    reinstalar       10   mudou só o que fica embaixo das camadas do tema, dentro dos limites do instalador
    versao_nova      20   mudou a assinatura do servidor, a base ou a versão do elements.data, ou passou dos limites
    revisao_manual   30   mudou o interfaces.pck ou o grupo "servidor" dos efeitos
    (erro)            1   origem inválida ou pacote ilegível: sem veredito
O resultado vai também para saida\\verificacao.json.
"""
import fnmatch
import hashlib
import json
import os
import sys
import projeto as PJ  # noqa: E402
import traducoes as TD
from pck import Pck

MOTOR = PJ.MOTOR
CONTEUDO = os.path.join(PJ.SAIDA_INSTALADOR, "conteudo")
SAIDA = PJ.SAIDA_TEMA
REFERENCIA = os.path.join(SAIDA, "verificacao_referencia.json")
GRAVIDADE = {"nada_mudou": 0, "reinstalar": 10, "versao_nova": 20, "revisao_manual": 30}
MENSAGEM = {
    "nada_mudou": "Nada mudou: o servidor está igual ao que a versão {v} espera. Não é preciso fazer nada.",
    "reinstalar": "Basta reinstalar: o servidor mudou só arquivos que ficam embaixo do tema. Não é preciso versão nova; "
                  "os jogadores só precisam reinstalar a interface ou usar o Reparar do Configurador.",
    "versao_nova": "Precisa de versão nova: o servidor mudou algo que a versão {v} leva pronto. Rode atualizar_versao.bat "
                   "para montar a próxima versão (nada é enviado sozinho).",
    "revisao_manual": "Precisa de revisão manual: o servidor mudou algo que a montagem não absorve sozinha. Veja a lista "
                      "abaixo e decida antes de montar uma versão nova.",
}


class ErroVerificacao(Exception):
    pass


def _motor():
    if MOTOR not in sys.path:
        sys.path.insert(0, MOTOR)
    import _base  # noqa: F401
    import camadas as C
    import conteudo as CT
    return C, CT


def sha(d):
    return hashlib.sha256(d).hexdigest()


def resumo_interfaces(origem):
    """{nome: sha256} de todas as entradas do interfaces.pck do servidor."""
    C, _CT = _motor()
    p = os.path.join(origem, "interfaces.pck")
    with open(p, "rb") as f:
        t = C.Tabela(f)
        return {n: sha(C.ler_entrada(f, t, n)) for n in sorted(t.indice)}


def resumo_efeitos_servidor(origem, efeitos):
    """{caminho: sha256 no gfx.pck do servidor (None se não existe)} dos efeitos do grupo 'servidor'."""
    C, _CT = _motor()
    nomes = [e["caminho"] for e in efeitos if e.get("grupo") == "servidor"]
    if not nomes:
        return {}
    with open(os.path.join(origem, "gfx.pck"), "rb") as f:
        t = C.Tabela(f)
        return {n: (sha(C.ler_entrada(f, t, n.lower())) if n.lower() in t.indice else None) for n in nomes}


def comparar_manifesto(tabela, manifesto, do_tema, CT):
    """Como precondicoes.comparar_base do instalador, mas com os nomes das entradas mudadas."""
    fora = dict(manifesto)
    for nome in do_tema:
        fora.pop(CT.resumo_nome(nome), None)
    total = len(fora)
    mudadas, a_mais = [], []
    for nome, tam in tabela.nomes_e_tamanhos():
        if nome in do_tema:
            continue
        esp = fora.pop(CT.resumo_nome(nome), None)
        if esp is None:
            a_mais.append(nome)
        elif esp != tam:
            mudadas.append(nome)
    return {"total": total, "mudadas": sorted(mudadas), "ausentes": len(fora), "a_mais": sorted(a_mais),
            "proporcao": (len(mudadas) + len(fora)) / max(1, total)}


def carimbos(origem, nomes):
    return {n: (os.path.getsize(os.path.join(origem, n)), os.path.getmtime(os.path.join(origem, n)))
            for n in nomes if os.path.isfile(os.path.join(origem, n))}


def verificar(origem, TY, conteudo_dir=CONTEUDO, aviso_base=30, base_md5=None, efeitos=None, referencia=REFERENCIA,
              traducoes=None):
    """dict com veredito, motivos [(veredito, texto)], versão, por pacote e avisos. ErroVerificacao sem veredito."""
    C, CT = _motor()
    if not origem or not os.path.isdir(origem):
        raise ErroVerificacao(f"a origem {origem!r} não existe")
    for n in ("surfaces.pck", "interfaces.pck", "gfx.pck", os.path.join("data", "elements.data")):
        if not os.path.isfile(os.path.join(origem, n)):
            raise ErroVerificacao(f"falta {n} em {origem}")
    publicadas = TY.versoes_publicadas()
    if not publicadas:
        raise ErroVerificacao("nenhuma versão publicada em distribuicao")
    v = publicadas[-1]
    meta = TY.ler_versao(v)
    if not os.path.isfile(os.path.join(conteudo_dir, "conteudo.json")):
        raise ErroVerificacao(f"falta o conteúdo do instalador em {conteudo_dir}; monte o instalador da {v} antes")
    ct = CT.Conteudo(conteudo_dir)
    if ct.versao != v:
        raise ErroVerificacao(f"o conteúdo do instalador é da {ct.versao}, e a última versão é a {v}; monte o instalador")
    nomes_lidos = [n for n in ct.info["base"]] + ["interfaces.pck", "gfx.pck", os.path.join("data", "elements.data")]
    antes = carimbos(origem, nomes_lidos)
    motivos, pacotes, avisos, base_mudadas = [], {}, [], []
    try:
        # 1) assinatura do servidor (a mesma conta da sincronização), só em memória
        m = TY.Montagem(origem)
        try:
            ass = m.camada_servidor()
            rel = dict(m.rel)
        finally:
            m.fechar()
        srv_meta = meta.get("servidor") or {}
        if ass != srv_meta.get("assinatura"):
            det = []
            for k, novos in (rel.get("atlas") or {}).items():
                ant = (srv_meta.get("atlas") or {}).get(k)
                if ant != novos["novos"]:
                    det.append(f"atlas iconlist_{k}: {ant} → {novos['novos']} ícones novos")
            if rel.get("novos") != srv_meta.get("novos"):
                det.append(f"arquivos que só o servidor tem: {srv_meta.get('novos')} → {rel.get('novos')}")
            motivos.append(("versao_nova", "a assinatura do servidor mudou (atlas de ícones, \"sempre do servidor\", mapas "
                                           "ou arquivos novos)" + (": " + "; ".join(det) if det else "")))
        # 2) pacotes contra os manifestos do instalador (limites de 2% e de 30 arquivos)
        for nome in sorted(ct.info["base"]):
            p = os.path.join(origem, nome)
            if not os.path.isfile(p):
                motivos.append(("versao_nova", f"{nome} não existe no servidor"))
                continue
            do_tema = {C.nome_chave(e["nome_bruto"]): e["tamanho"] for e in ct.indice(nome)} \
                if ct.tem(f"tema/{nome}.idx") else {}
            r = comparar_manifesto(C.abrir_tabela(p), ct.manifesto(nome), do_tema, CT)
            pacotes[nome] = r
            n = len(r["mudadas"]) + r["ausentes"]
            if r["proporcao"] > ct.info["limite_base"] or n > aviso_base:
                motivos.append(("versao_nova", f"{nome}: {n} de {r['total']} arquivos diferem do manifesto "
                                               f"({r['proporcao']:.1%}); o instalador bloquearia ou pediria confirmação"))
            elif n or r["a_mais"]:
                lista = r["mudadas"][:20] + ([f"(+{r['ausentes']} ausentes)"] if r["ausentes"] else [])
                motivos.append(("reinstalar", f"{nome}: {len(r['mudadas'])} mudados, {r['ausentes']} ausentes e "
                                              f"{len(r['a_mais'])} novos, embaixo das camadas do tema"
                                + (f": {', '.join(lista)}" if lista else "")))
        # 3) elements.data: base (md5) e versão (4 primeiros bytes)
        with open(os.path.join(origem, "data", "elements.data"), "rb") as f:
            el = f.read()
        if base_md5 is None:
            base_md5 = json.load(open(os.path.join(PJ.ELEMENTOS, "base.json"), encoding="utf-8"))["md5"]
        if hashlib.md5(el).hexdigest() != base_md5:
            motivos.append(("versao_nova", f"o elements.data do servidor mudou (md5 {hashlib.md5(el).hexdigest()[:12]}…, "
                                           f"a base do tema é {base_md5[:12]}…)"))
        if el[:4].hex() != ct.info.get("elements_versao", el[:4].hex()):
            motivos.append(("versao_nova", f"a versão do elements.data mudou ({ct.info.get('elements_versao')} → {el[:4].hex()})"))
        # 4) interfaces.pck e grupo "servidor" dos efeitos, contra o resumo da última sincronização
        atual_if = resumo_interfaces(origem)
        if efeitos is None:
            efeitos = json.load(open(os.path.join(PJ.RECEITAS, "efeitos.json"), encoding="utf-8"))["arquivos"]
        atual_ef = resumo_efeitos_servidor(origem, efeitos)
        ref = (srv_meta.get("resumo") or {})
        if not ref:
            if os.path.isfile(referencia):
                ref = json.load(open(referencia, encoding="utf-8"))
                avisos.append(f"a {v} não tem o resumo do interfaces.pck; usada a referência guardada na primeira verificação")
            else:
                ref = {"interfaces": atual_if, "efeitos_servidor": atual_ef, "versao": v}
                os.makedirs(os.path.dirname(referencia), exist_ok=True)
                with open(referencia, "w", encoding="utf-8") as f:
                    json.dump(ref, f, ensure_ascii=False, indent=1)
                avisos.append(f"a {v} não tem o resumo do interfaces.pck e dos efeitos do servidor; o servidor atual "
                              "passa a ser a referência (saida\\verificacao_referencia.json)")
        anterior_if = ref.get("interfaces", {})
        dif_if = sorted(k for k in set(atual_if) | set(anterior_if)
                        if atual_if.get(k) != anterior_if.get(k))
        if dif_if:
            motivos.append(("revisao_manual", f"interfaces.pck do servidor mudou: {', '.join(dif_if[:30])}"
                                              + (f" (e mais {len(dif_if) - 30})" if len(dif_if) > 30 else "")))
        trad = None
        reg = TD.ler() if traducoes is None else traducoes
        with Pck(os.path.join(origem, "surfaces.pck")) as p:
            imagens = TD.por_situacao({"linhas": TD.comparar_imagens(p, reg)}, *TD.ABERTAS)
        if dif_if or imagens:  # quais traduções o servidor mudou; a decisão é do usuário
            with Pck(os.path.join(origem, "interfaces.pck")) as p:
                trad = TD.comparar(p, reg)
            trad["linhas"] += imagens
            abertas = TD.por_situacao(trad, *TD.ABERTAS)
            trad = {"abertas": abertas, "novos": trad["novos"]}
            if abertas:
                motivos.append(("revisao_manual", f"{len(abertas)} tradução(ões) mudaram no servidor; veja e decida "
                                                  "com: python -m codigo.tema.tema_yakuza traducoes conferir"))
        padroes = [p.lower() for p in getattr(TY, "TEMA", {}).get("servidor", {}).get("interfaces_do_servidor", [])]
        de_fora = sorted(k for k in set(atual_if) - set(anterior_if)
                         if k.endswith(".xml") and not any(fnmatch.fnmatchcase(k, p.replace("[", "[[]")) for p in padroes))
        # Nas camadas 0–2 a base inteira é o interfaces.pck atual. O filtro só
        # controla a inclusão de janelas no caminho legado de base recriada.
        if de_fora and getattr(TY, "TEMA", {}).get("camada_janelas") is None:
            motivos.append(("revisao_manual", "janelas novas do servidor que ficariam de fora do pacote (tema.json -> "
                                              f"servidor.interfaces_do_servidor): {', '.join(de_fora[:30])}"
                                              + (f" (e mais {len(de_fora) - 30})" if len(de_fora) > 30 else "")))
        dif_ef = sorted(k for k in set(atual_ef) | set(ref.get("efeitos_servidor", {}))
                        if atual_ef.get(k) != ref.get("efeitos_servidor", {}).get(k))
        if dif_ef:
            motivos.append(("revisao_manual", f"efeitos do grupo servidor mudaram: {', '.join(dif_ef)}"))
        # 5) entradas da base que eram iguais ao servidor e mudaram nele: a montagem passa a seguir o servidor, então
        #    só entram no relatório (não mudam o veredito)
        if getattr(TY, "usa_base_recriada", lambda: False)():
            import base as BS
            base_mudadas = [f"{p}: {n} ({o})" for p, n, o in BS.comparar_servidor(PJ.BASE_DADOS, origem)]
            if base_mudadas:
                avisos.append(f"{len(base_mudadas)} entrada(s) da base que eram iguais ao servidor mudaram nele; a "
                              "montagem passa a seguir o servidor (lista em base_mudadas no relatório)")
    except (OSError, ValueError, KeyError) as ex:
        raise ErroVerificacao(f"não consegui ler a origem ({ex})")
    finally:
        if carimbos(origem, nomes_lidos) != antes:
            raise ErroVerificacao("ATENÇÃO: arquivos da origem mudaram durante a verificação")
    veredito = max((x for x, _t in motivos), key=GRAVIDADE.get, default="nada_mudou")
    return {"veredito": veredito, "codigo": GRAVIDADE[veredito], "versao": v, "origem": origem,
            "mensagem": MENSAGEM[veredito].format(v=v), "motivos": [{"veredito": x, "texto": t} for x, t in motivos],
            "pacotes": {k: {**r, "mudadas": r["mudadas"][:200], "a_mais": r["a_mais"][:200]} for k, r in pacotes.items()},
            "interfaces": {"novas": [k for k in dif_if if k not in anterior_if],
                           "removidas": [k for k in dif_if if k not in atual_if],
                           "alteradas": [k for k in dif_if if k in atual_if and k in anterior_if]},
            "traducoes": trad, "avisos": avisos, "base_mudadas": base_mudadas[:500]}


def gravar(resultado, destino=os.path.join(SAIDA, "verificacao.json")):
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=2)
    return destino


def mostrar(r):
    print(f"\n=== Verificação do servidor (última versão: {r['versao']}) ===")
    print(r["mensagem"])
    for a in r["avisos"]:
        print(f"  aviso: {a}")
    for mtv in r["motivos"]:
        print(f"  [{mtv['veredito']}] {mtv['texto']}")
    trad = r.get("traducoes")
    if trad:
        if trad["abertas"]:
            TD.mostrar({"linhas": trad["abertas"], "novos": trad["novos"]})
        else:
            print("  nenhuma tradução foi afetada pela mudança das janelas")
            TD.mostrar({"linhas": [], "novos": trad["novos"]})
