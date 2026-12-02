"""Testes do modo Avançado das skins.

    python testar_skins_avancadas.py

1) Regras, faixas, catálogo, exportar e importar sobre a base oficial do tema e os pacotes do jogo (só leitura).
2) Integração com o núcleo numa cena sintética (a do testar_opcoes), em pasta temporária: modos exclusivos, remover,
   voltar ao Preset, troca inválida com aviso e o Avançado reproduzindo o Preset byte a byte.
"""
import json
import os
import shutil
import struct
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import testar_opcoes as TO  # noqa: E402
import dados_jogo as D  # noqa: E402
import nucleo as N  # noqa: E402
import skins_avancadas as SKA  # noqa: E402

SA = D.SA
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(AQUI)), "tema_yakuza"))
import elementos as EL  # noqa: E402
import tema_yakuza as TY  # noqa: E402

falhas = []
ok = TO.ok
TO.falhas = falhas


def troca(alvo, origem, animacao=False, icone="manter", chao="origem"):
    return {"alvo": alvo, "origem": origem, "animacao": animacao, "icone": icone, "chao": chao}


def com_faixas(dados, fx):
    d = bytearray(dados)
    for off, b in fx:
        d[off:off + len(b)] = b
    return bytes(d)


# ---------------------------------------------------------------- 1) sobre a base oficial

def t_base(tmp):
    print("1) Forma das trocas")
    n = SKA.normalizar([troca(1, 2), {"alvo": "3", "origem": 4}, troca(1, 5), {"alvo": 6, "origem": 7, "icone": "x"},
                        {"alvo": True, "origem": 2}, troca(8, 9, True)])
    ok(n == [troca(1, 5), troca(8, 9, True)], f"malformadas saem, alvo repetido vale a última ({n})")
    ok(len(SKA.normalizar([troca(i, i + 1) for i in range(1, 400)])) == 200, "no máximo 200 trocas")
    ok(SKA.normalizar("x") is None, "não lista: recusada")
    comprimento = len(json.dumps({"skins_avancadas": [troca(99999, 99999, True, "origem", "manter")] * 200}))
    ok(comprimento < 20000, f"200 trocas cabem na linha de comando ({comprimento} caracteres)")

    base = open(EL.BASE, "rb").read()
    pac = SA.Pacotes(EL.pasta_pacotes(TY.TEMA["caminhos"]), aviso=lambda m: None)
    try:
        print("2) Faixas")
        avisos = []
        pub = SA.ler_receita(SA.RECEITA_PUBLICA)
        trocas = [troca(s["alvo"], s["origem"], bool(s.get("subtipo"))) for s in pub]
        av = com_faixas(base, SKA.faixas(base, trocas, pac, avisos))
        el = SA.Elementos(dados=base)
        SA.aplicar_receita(el, pac, pub)
        ok(av == bytes(el.d) and not avisos, "as três bestas pelo Avançado = mesmos bytes da receita do Preset")
        espada = next(a for a in SA.Elementos(dados=base).armas if a.sub == 18)
        adaga = next(a for a in SA.Elementos(dados=base).armas if a.sub in (23755, 25719))
        avisos = []
        fx = SKA.faixas(base, [troca(14887, espada.id), troca(424242, 61706), troca(adaga.id, 61706),
                               troca(14887, 14887), troca(14891, 62392, True)], pac, avisos)
        d = SA.Elementos(dados=com_faixas(base, fx))
        ok(len(avisos) == 4 and d.arma_por_id[14891].sub == 96, f"quatro inválidas viram aviso e a válida entra ({len(avisos)})")
        ok(any("outro grupo" in a for a in avisos) and any("não existe" in a for a in avisos), "avisos dizem o motivo")
        avisos = []
        fx = SKA.faixas(base, [troca(14887, 61706, False, "origem", "manter")], pac, avisos)
        d0, d1 = SA.Elementos(dados=base), SA.Elementos(dados=com_faixas(base, fx))
        a0, a1, v = d0.arma_por_id[14887], d1.arma_por_id[14887], d0.item(61706)
        ok(a1.sub == a0.sub and a1.icone == v.icone and a1.chao == a0.chao and a1.dir == (v.esq or v.dir),
           "sem animação: subtipo igual; ícone da skin; chão mantido; modelo na mão da besta")
        reg0, reg1 = base[a0.off:a0.off + SA.TAM_ARMA], com_faixas(base, fx)[a0.off:a0.off + SA.TAM_ARMA]
        mud = {i for i in range(SA.TAM_ARMA) if reg0[i] != reg1[i]}
        ok(all(SA.A_DIR <= i < SA.A_ICONE + SA.CAMPO for i in mud), "projétil, atributos e nível não mudam")
        ok(com_faixas(base, fx)[:a0.off] == base[:a0.off] and com_faixas(base, fx)[a0.off + SA.TAM_ARMA:] == base[a0.off + SA.TAM_ARMA:],
           "fora da arma, byte a byte igual")
        try:
            SKA.faixas(b"\0" * 64, [troca(1, 2)], pac, [])
            ok(False, "formato desconhecido: erro")
        except ValueError:
            ok(True, "formato desconhecido: erro")

        print("3) Catálogo e ícones (pacotes do jogo, só leitura)")
        jogo = EL.pasta_pacotes(TY.TEMA["caminhos"])
        cache = os.path.join(tmp, "cache")
        c = SKA.catalogo(base, jogo, cache)
        grupos = {g["nome"] for g in c["grupos"]}
        subs = {s["nome"] for g in c["grupos"] for s in g["subtipos"]}
        ok(grupos == {"Espada", "Acha", "Machado/Martelo", "Longo Alcance", "Punhos", "Magia"}, "só os 6 grupos da 1.2.6")
        ok("Item com limite de tempo" not in subs and {"Garra", "Punho de Ferro"} <= subs, "subtipos escondidos fora")
        el = SA.Elementos(dados=base)
        ok(all(SA.tipo_visivel(el, a["grupo"], a["subtipo"]) for a in c["armas"]) and len(c["armas"]) > 2000,
           f"só armas visíveis ({len(c['armas'])})")
        ok(all(m["acao"] not in (5, 11, 12, 13, 14) and m["grupos"] for m in c["moda"]), "moda de grupo escondido fora")
        ok(not any(SA.e_teste(x["nome"]) for x in c["armas"] + c["moda"]), "registros de teste fora")
        sup = next(a for a in c["armas"] if a["id"] == 14887)
        ok(sup["nivel"] == 99 and sup["icone"] >= 0, "Supernova com nível 99 e ícone")
        png = open(c["folha"], "rb").read()
        n_ic = max(x["icone"] for x in c["armas"] + c["moda"]) + 1
        larg, alt = struct.unpack(">II", png[16:24])
        ok(png[:8] == b"\x89PNG\r\n\x1a\n" and larg == c["colunas"] * 32 and alt >= (n_ic + c["colunas"] - 1) // c["colunas"] * 32,
           f"folha PNG com {n_ic} ícones ({larg}×{alt})")
        ok(not c["cache"] and SKA.catalogo(base, jogo, cache)["cache"], "segunda vez: do cache")
        ok(not SKA.catalogo(base[:-1] + b"x", jogo, cache)["cache"], "elements.data diferente: refaz")

        print("4) Exportar e importar")
        arq = os.path.join(tmp, "minhas.yakskins")
        r = SKA.exportar(base, [troca(14887, 61706, True), troca(14920, 62436)], arq)
        j = json.load(open(arq, encoding="utf-8"))
        ok(r["skins"] == 2 and j["formato"] == "yakuza-skins" and j["versao"] == 1 and set(j) == {"formato", "versao", "skins"},
           "arquivo com formato, versão e as skins")
        ok(all(set(s) == {"alvo", "origem", "animacao", "icone", "chao", "nome_alvo", "nome_origem"} for s in j["skins"])
           and j["skins"][0]["nome_alvo"] == "★Supernova", "só ids, nomes e opções")
        txt = open(arq, encoding="utf-8").read().lower()
        ok(not any(x in txt for x in ("c:\\\\", "users", "the classic", os.environ.get("USERNAME", "#").lower())), "nada da pasta ou do PC")
        r = SKA.importar(base, arq)
        ok([l["situacao"] for l in r["linhas"]] == ["valida", "valida"] and r["trocas"] == SKA.normalizar(j["skins"]), "ida e volta")
        j["skins"][0]["nome_alvo"] = "Outro nome"
        j["skins"].append(dict(j["skins"][1], alvo=424242))
        j["skins"].append(dict(j["skins"][1], alvo=14887, origem=espada.id))
        j["skins"].append(dict(j["skins"][1], alvo=adaga.id, origem=61706))
        json.dump(j, open(arq, "w", encoding="utf-8"), ensure_ascii=False)
        r = SKA.importar(base, arq)
        sit = [l["situacao"] for l in r["linhas"]]
        ok(sit == ["nome_diferente", "valida", "recusada", "recusada", "recusada"], f"classificação por linha ({sit})")
        ok(all(l.get("motivo") for l in r["linhas"] if l["situacao"] == "recusada"), "recusadas com motivo")
        ok(len(r["trocas"]) == 2, "só as válidas entram")
        r = SKA.importar(base, SA.RECEITA)
        ok(r["receita"] and all(l["situacao"] == "valida" for l in r["linhas"]) and len(r["trocas"]) == 5
           and r["trocas"][0]["animacao"], "receita skins_armas.json aceita (subtipo vira animação)")
        for nome, conteudo in (("ruim.yakskins", "não é json"), ("outro.yakskins", '{"formato": "x", "skins": []}'),
                               ("versao.yakskins", '{"formato": "yakuza-skins", "versao": 9, "skins": []}'),
                               ("grande.yakskins", " " * (SKA.MAX_ARQUIVO + 1))):
            p = os.path.join(tmp, nome)
            open(p, "w", encoding="utf-8").write(conteudo)
            ok(TO.erro(lambda: SKA.importar(base, p)) == "arquivo_invalido", f"arquivo inválido: {nome}")
    finally:
        pac.fechar()


# ---------------------------------------------------------------- 2) integração com o núcleo (cena sintética)

def acoes_sinteticas(dados):
    """Na cena sintética: Besta = ação 7, Arco = ação 6, e a moda 62392 é de arco (como no jogo)."""
    d = bytearray(dados)
    o = 8 + 4 + 4 + 68 + 4
    for k, acao in ((0, 7), (1, 6)):
        struct.pack_into("<I", d, o + k * 356 + SA.S_ACAO, acao)
    q = d.find("时装动作_".encode("gbk")) - SA.M_ACAO
    struct.pack_into("<I", d, q + SA.M_TIPO_ACAO, 6)
    return bytes(d)


def t_cena(raiz):
    print("5) Núcleo: modos, remover, voltar ao Preset e avisos (cena sintética)")
    grupos, existe = SA.GRUPOS_126, SA.Pacotes.existe
    SA.GRUPOS_126 = {1: ("Longo alcance", ("Arqueiro",))}
    SA.Pacotes.existe = lambda self, c: True
    try:
        c = TO.Cena(raiz)
        j = c.com_elements(acoes_sinteticas(TO.elements()))
        e0 = TO.ler(j, D.ARQUIVO)
        opc = dict(TO.OPC, skins_modo="preset", skins_avancadas=[])
        c.motor(j).aplicar(dict(opc, bestas=TO.BESTAS))
        e_pre = TO.ler(j, D.ARQUIVO)
        ok(all(TO.arma(e_pre, i)[3] == 96 for i in TO.BESTAS), "Preset: as três bestas mudam")
        r = c.motor(j).aplicar(dict(opc, bestas=TO.BESTAS, skins_modo="avancado"))
        ok(TO.ler(j, D.ARQUIVO) == e0 and r["opcoes"]["bestas"] == TO.BESTAS,
           "Avançado com a lista vazia: as bestas voltam, e a escolha do Preset fica guardada")
        av = [troca(i, 62392, True) for i in TO.BESTAS]
        r = c.motor(j).aplicar(dict(opc, bestas=TO.BESTAS, skins_modo="avancado", skins_avancadas=av))
        ok(TO.ler(j, D.ARQUIVO) == e_pre, "Avançado com as bestas do preset = mesmos bytes do Preset")
        r = c.motor(j).aplicar(dict(opc, bestas=TO.BESTAS, skins_modo="avancado", skins_avancadas=av[:2]))
        e = TO.ler(j, D.ARQUIVO)
        ok(TO.arma(e, 14892) == TO.arma(e0, 14892) and TO.arma(e, 14887) == TO.arma(e_pre, 14887), "remover uma: só ela volta")
        com_ruim = av[:2] + [troca(424242, 62392), troca(14892, 500)]
        r = c.motor(j).aplicar(dict(opc, bestas=TO.BESTAS, skins_modo="avancado", skins_avancadas=com_ruim))
        e = TO.ler(j, D.ARQUIVO)
        ok(any("424242" in a and "ignorada" in a for a in r["avisos"]), "troca inválida: aviso no resultado")
        ok(TO.arma(e, 14892)[0] == "Models\\弓\\x.ecm" and TO.arma(e, 14887) == TO.arma(e_pre, 14887),
           "as outras trocas (besta com visual do arco comum) são aplicadas")
        ok(c.motor(j).conferir(dict(opc, skins_modo="avancado", skins_avancadas=com_ruim))["avisos"], "conferir mostra o aviso")
        r = c.motor(j).aplicar(dict(r["opcoes"], skins_modo="preset"))
        ok(TO.ler(j, D.ARQUIVO) == e_pre and r["opcoes"]["skins_avancadas"] == SKA.normalizar(com_ruim),
           "voltar ao Preset: valem as bestas do Preset, e a lista do Avançado continua guardada")
        m = c.motor(j)
        ok(m.dados_originais(D.ARQUIVO) == e0, "dados originais: o arquivo de antes das skins (para o catálogo)")
        st = m.est.ler()
        for k in ("skins_modo", "skins_avancadas"):
            st["opcoes"].pop(k)
        TO.E.gravar_json(m.est.arq, st)
        r = c.motor(j).aplicar()
        ok(r["opcoes"]["skins_modo"] == "preset" and TO.ler(j, D.ARQUIVO) == e_pre, "estado antigo = Preset, como estava")
        ok(TO.erro(lambda: c.motor(j).aplicar(dict(opc, skins_modo="outro"))) == "opcao_invalida", "modo desconhecido: recusado")
        c.motor(j).desfazer()
        ok(TO.ler(j, D.ARQUIVO) == e0, "desfazer: o elements.data de antes")
        arqs = list(c.ct["v1"].info["arquivos"])
        ok("skins_avancadas" in c.ct["v1"].info["modulos"] and not any("catalogo" in a or "icones_armas" in a or "iconlist" in a for a in arqs),
           "conteúdo com o módulo, sem catálogo nem ícones de armas")
        import montar as MT
        ok("skins_avancadas.py" in MT.MOTOR, "skins_avancadas.py vai no pacote do motor")
    finally:
        SA.GRUPOS_126, SA.Pacotes.existe = grupos, existe


def main():
    raiz = tempfile.mkdtemp(prefix="yakuza_skins_")
    try:
        t_base(raiz)
        t_cena(os.path.join(raiz, "cena"))
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    for f in falhas:
        print("  - " + f)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
