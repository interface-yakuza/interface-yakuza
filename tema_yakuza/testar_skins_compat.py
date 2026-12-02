"""Testes da compatibilidade das skins: tipo de ação, grupos da 1.2.6, nível e o planejar.

    python testar_skins_compat.py

Usa a base oficial do tema (entradas\\servidor\\elementos\\elements.data) e os pacotes do jogo só para leitura.
"""
import os
import sys

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import elementos as EL  # noqa: E402
import tema_yakuza as TY  # noqa: E402

SA = EL.SA
falhas = []


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def nome_sub(el, nome, maj=None):
    return next(s for (m, s) in el.armas_do_tipo if el.subtipos[s] == nome and (maj is None or m == maj))


def main():
    el = SA.Elementos(EL.BASE)
    pac = SA.Pacotes(EL.pasta_pacotes(TY.TEMA["caminhos"]))
    try:
        print("1) Grupos e subtipos da 1.2.6")
        vis = {el.maiores[m] for m in el.maiores if SA.grupo_visivel(el, m)}
        conferir(vis == {"Espada", "Acha", "Machado/Martelo", "Longo Alcance", "Punhos", "Magia"}, f"6 grupos visíveis ({sorted(vis)})")
        esc = {el.maiores[m] for m in el.maiores if not SA.grupo_visivel(el, m)}
        conferir({"Adagas", "Orbe", "Sabre", "Foice", "Chicote Longo"} <= esc, f"grupos de outras classes escondidos ({sorted(esc)})")
        conferir(not SA.grupo_visivel(el, 999999), "grupo desconhecido escondido")
        conferir(not SA.subtipo_visivel(el, 22387), "'Item com limite de tempo' escondido")
        conferir(SA.subtipo_visivel(el, 183) and SA.subtipo_visivel(el, 184), "Punho de Ferro e Garra visíveis")
        visiveis = [a for a in el.armas if SA.tipo_visivel(el, a.maj, a.sub)]
        conferir(len(visiveis) == 2855 - 588 - 40, f"armas visíveis = 2855 - 588 - 40 ({len(visiveis)})")

        print("2) Tipo de ação")
        acoes = {el.subtipos[s]: a for s, a in el.acao_sub.items() if s in (96, 209, 210, 184, 336, 339, 340, 76, 18)}
        conferir(acoes == {"Arco": 6, "Besta": 7, "Funda": 9, "Garra": 8, "Espada Mágica": 0, "Roda": 0, "Cajado": 2,
                           "Espada": 0}, f"ações dos subtipos ({acoes})")
        arcos_moda = [m for m in el.armas_moda if m.tipo_acao == 6 and not SA.e_teste(m.nome)]
        conferir(len(arcos_moda) >= 140, f"armas de moda de arco ({len(arcos_moda)})")
        adaga = next(m for m in el.armas_moda if m.tipo_acao == 11)
        conferir(SA.grupos_do_visual(el, adaga, True) == set(), "moda de adaga sem grupo visível")
        haste = next(m for m in el.armas_moda if m.tipo_acao == 2 and not SA.e_teste(m.nome))
        conferir(SA.grupos_do_visual(el, haste, True) == {5, 292}, "moda de haste longa vale para Acha e Magia")

        print("3) Compatibilidade")
        besta = el.arma_por_id[14887]
        espada = next(a for a in el.armas if a.sub == 18)
        arco = next(a for a in el.armas if a.sub == 96)
        aguia = el.item(61706)
        conferir(SA.compatibilidade(el, besta, espada) is None, "besta <- espada: recusada")
        conferir(SA.compatibilidade(el, besta, arco) == "grupo", "besta <- arco comum: mesmo grupo")
        conferir(SA.compatibilidade(el, besta, aguia) == "grupo", "besta <- arco de moda: mesmo grupo")
        conferir(SA.subtipo_para_animacao(el, besta, aguia) == 96, "animação do arco de moda numa besta = Arco")
        conferir(SA.compatibilidade(el, arco, aguia) == "igual", "arco <- arco de moda: mesma animação")
        conferir(SA.subtipo_para_animacao(el, arco, aguia) is None, "arco <- arco de moda: sem troca de subtipo")
        cajado = el.arma_por_id[14922]
        conferir(SA.compatibilidade(el, cajado, haste, True) == "igual", "cajado de mago <- moda de haste longa: igual")
        roda = el.arma_por_id[14920]
        conferir(SA.compatibilidade(el, roda, el.item(62436)) == "igual", "roda <- Diversão Contagiante: igual")

        print("4) Temática e registros de teste")
        maca = next(m for m in el.armas_moda if m.nome.startswith("Maçã do Amor"))
        conferir(SA.tematica(maca), "Maçã do Amor é temática")
        conferir(not SA.tematica(aguia), "Arco da Águia Branca não é temático")
        conferir(not SA.tematica(arco), "arma comum nunca é temática")
        conferir(SA.e_teste("N/A测试弓") and SA.e_teste("Cancelar") and not SA.e_teste("★Supernova"), "registros de teste")

        print("5) Nível")
        conferir(besta.nivel == 99 and el.arma_por_id[14892].nivel == 100, "nível da Supernova (99) e do Trovão (100)")
        conferir(max(a.nivel for a in visiveis) <= 150, "níveis acima de 150 só nos subtipos escondidos")

        print("6) planejar")
        try:
            SA.planejar(el, pac, {"alvo": 14887, "origem": espada.id})
            conferir(False, "besta <- espada recusada no planejar")
        except ValueError as ex:
            conferir("outro grupo" in str(ex), f"besta <- espada recusada no planejar ({ex})")
        for receita in (SA.RECEITA, SA.RECEITA_PUBLICA):
            erros = []
            for s in SA.ler_receita(receita):
                try:
                    SA.planejar(el, pac, s)
                except ValueError as ex:
                    erros.append(f"{s['alvo']}: {ex}")
            conferir(not erros, f"{os.path.basename(receita)} continua válida {erros or ''}")
    finally:
        pac.fechar()
    print()
    print("TUDO OK" if not falhas else f"{len(falhas)} FALHA(S)")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
