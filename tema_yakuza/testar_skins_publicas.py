"""Testes do elements.data só com as skins, em pastas temporárias.

    python testar_skins_publicas.py

Usa a base oficial do tema e os pacotes do jogo só para leitura. Confere:
- com as torres ativas, o só skins difere do completo só nos campos das torres, que ficam iguais aos da base;
- as skins aplicadas são as mesmas nos dois;
- com as torres inativas, os dois são idênticos;
- receita de skins com erro não grava nada.
"""
import json
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import elementos as EL  # noqa: E402
import tema_yakuza as TY  # noqa: E402

falhas = []


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def main():
    pasta_pcks = EL.pasta_pacotes(TY.TEMA["caminhos"])
    base = open(EL.BASE, "rb").read()
    with tempfile.TemporaryDirectory() as tmp:
        so = os.path.join(tmp, "so_skins")
        completo = os.path.join(tmp, "completo")
        print("1) Público (skins_armas_public.json, sem torres) x completo (skins_armas.json + torres)")
        i_so = EL.montar(so, pasta_pcks, receita=EL.SA.RECEITA_PUBLICA, mostrar=None, com_torres=False)
        i_c = EL.montar(completo, pasta_pcks, mostrar=None)
        d_so = open(os.path.join(so, EL.NOME), "rb").read()
        d_c = open(os.path.join(completo, EL.NOME), "rb").read()
        conferir("torres" in i_c and "torres" not in i_so, "só o completo tem as torres no elements.json")
        conferir(not os.path.exists(os.path.join(so, EL.PASTA_SOLTOS)), "público sem soltos nem pacote de apoio")
        pub_ids = [s["alvo"] for s in i_so["skins"]]
        comp_ids = [s["alvo"] for s in i_c["skins"]]
        conferir(pub_ids == [14891, 14887, 14892], f"público só com 14891, 14887 e 14892 ({pub_ids})")
        conferir(comp_ids == [14891, 14887, 14892, 14920, 14922], f"completo com as 5 skins ({comp_ids})")
        so_extras = [14920, 14922]
        el_base = EL.SA.Elementos(dados=base)
        regs = [(el_base.arma_por_id[i].off, el_base.arma_por_id[i].off + EL.SA.TAM_ARMA) for i in so_extras]
        conferir(all(d_so[a:b] == base[a:b] for a, b in regs), "armas 14920 e 14922 do público iguais às da base")
        plano, _r = EL.planejar_torres(d_so, pasta_pcks)
        faixas = plano.faixas()
        conferir(all(d_so[a:b] == base[a:b] for a, b in faixas), "campos das torres do público iguais aos da base")
        difs = [i for i in range(len(d_so)) if d_so[i] != d_c[i]] if len(d_so) == len(d_c) else []
        fora = [i for i in difs if not any(a <= i < b for a, b in faixas + regs)]
        conferir(difs and not fora, f"diferenças só nas torres e nas armas só com extras ({len(difs)} bytes)")

        print("1b) Mesma receita, com e sem torres")
        so_full = os.path.join(tmp, "so_skins_receita_completa")
        EL.montar(so_full, pasta_pcks, mostrar=None, com_torres=False)
        d_sf = open(os.path.join(so_full, EL.NOME), "rb").read()
        difs = [i for i in range(len(d_sf)) if d_sf[i] != d_c[i]]
        conferir(difs and all(any(a <= i < b for a, b in faixas) for i in difs),
                 f"sem torres difere do completo só nos campos das torres ({len(difs)} bytes, {len(faixas)} campos)")
        d_so = d_sf  # a comparação com as torres inativas usa a mesma receita completa

        print("2) Torres inativas")
        rec = json.load(open(os.path.join(AQUI, "torres_alcance.json"), encoding="utf-8"))
        rec["ativo"] = False
        rec_path = os.path.join(tmp, "torres_inativa.json")
        json.dump(rec, open(rec_path, "w", encoding="utf-8"))
        c2 = os.path.join(tmp, "completo_sem_torres")
        EL.montar(c2, pasta_pcks, mostrar=None, receita_torres=rec_path)
        conferir(open(os.path.join(c2, EL.NOME), "rb").read() == d_so, "completo sem torres = só skins")

        print("3) Receita de skins com erro")
        ruim = os.path.join(tmp, "skins_ruim.json")
        open(ruim, "w", encoding="utf-8").write("{ isto não é json")
        destino = os.path.join(tmp, "nada")
        try:
            EL.montar(destino, pasta_pcks, receita=ruim, mostrar=None, com_torres=False)
            conferir(False, "receita com erro aborta")
        except EL.ErroElementos:
            conferir(not os.path.exists(os.path.join(destino, EL.NOME)), "receita com erro aborta sem gravar")
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    if falhas:
        print(f"{len(falhas)} falha(s).")
        sys.exit(1)
    print("Todos os testes passaram.")


if __name__ == "__main__":
    main()
