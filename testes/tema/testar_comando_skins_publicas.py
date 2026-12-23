"""Teste do comando skins-publicas, em cópias por hardlink das distribuições.

    python testar_comando_skins_publicas.py

As distribuições reais não são alteradas: o comando grava por arquivo temporário + rename, o que troca só o
link da cópia. Confere: sucesso na v1.0.0, 4 .pck e extras intactos, segunda execução recusada, base diferente
e receita pública com skin fora da versão recusadas sem alterar nada.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
import argparse  # noqa: E402

import elementos as EL  # noqa: E402
import tema_yakuza as TY  # noqa: E402

falhas = []


def conferir(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def espelhar(src, dst):
    for raiz, _d, arqs in os.walk(src):
        destino = os.path.join(dst, os.path.relpath(raiz, src))
        os.makedirs(destino, exist_ok=True)
        for a in arqs:
            try:
                os.link(os.path.join(raiz, a), os.path.join(destino, a))
            except OSError:
                shutil.copyfile(os.path.join(raiz, a), os.path.join(destino, a))


def aborta(versao):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            TY.cmd_skins_publicas(argparse.Namespace(versao=versao))
    except SystemExit as ex:
        return str(ex)
    return None


def main():
    reais = dict(TY.TEMA["caminhos"])
    versao = "v1.0.0"
    pasta_real = os.path.join(reais["distribuicao"], versao)
    if not os.path.isfile(os.path.join(pasta_real, "versao.json")):
        print("A v1.0.0 não está em distribuicao; teste do comando antigo de skins públicas pulado.")
        return
    real_antes = {n: open(os.path.join(pasta_real, n), "rb").read()
                  for n in ("versao.json", "versao.json.bak") if os.path.isfile(os.path.join(pasta_real, n))}
    real_lista = sorted(os.listdir(pasta_real))
    with tempfile.TemporaryDirectory(dir=os.path.dirname(reais["distribuicao"])) as tmp:
        dist, priv = os.path.join(tmp, "dist"), os.path.join(tmp, "priv")
        for v in (versao,):
            espelhar(os.path.join(reais["distribuicao"], v), os.path.join(dist, v))
            espelhar(os.path.join(reais["distribuicao_extras"], v), os.path.join(priv, v))
        pub, pv = os.path.join(dist, versao), os.path.join(priv, versao)
        # a v1.0.0 real já recebeu o elements.data público (tarefa 3.3): a cópia volta ao estado anterior
        # (remover/substituir só desfaz o hardlink da cópia; os arquivos reais não mudam)
        if os.path.isfile(os.path.join(pub, "versao.json.bak")):
            for n in (EL.NOME, "versao.json"):
                if os.path.exists(os.path.join(pub, n)):
                    os.remove(os.path.join(pub, n))
            os.replace(os.path.join(pub, "versao.json.bak"), os.path.join(pub, "versao.json"))
        TY.TEMA["caminhos"].update(distribuicao=dist, distribuicao_extras=priv)
        receita_real, base_real = EL.SA.RECEITA_PUBLICA, EL.conferir_base
        try:
            antes_pcks = {n: TY._retrato(pub)[n] for n in TY.PACOTES}
            antes_priv = TY._retrato(pv)

            print("1) Base diferente")
            EL.conferir_base = lambda: {**base_real(), "md5": "0" * 32}
            erro = aborta(versao)
            EL.conferir_base = base_real
            conferir(erro and "base oficial" in erro and not os.path.exists(os.path.join(pub, EL.NOME)),
                     "aborta e não grava nada")

            print("2) Receita pública com skin que a versão não tem")
            # A base do servidor evoluiu. Adaptar apenas o manifesto da cópia
            # temporária, rompendo o hardlink antes de gravar.
            manifesto = os.path.join(pv, "elementos.json")
            with open(manifesto, encoding="utf-8") as f:
                dados = json.load(f)
            dados["elementos"]["base"]["md5"] = base_real()["md5"]
            with open(manifesto + ".tmp", "x", encoding="utf-8") as f:
                json.dump(dados, f, ensure_ascii=False)
            os.replace(manifesto + ".tmp", manifesto)
            antes_priv = TY._retrato(pv)
            rec = json.load(open(receita_real, encoding="utf-8"))
            rec["skins"].append({"alvo": 99999999, "origem": 1})
            falsa = os.path.join(tmp, "skins_publica_falsa.json")
            json.dump(rec, open(falsa, "w", encoding="utf-8"), ensure_ascii=False)
            EL.SA.RECEITA_PUBLICA = falsa
            erro = aborta(versao)
            EL.SA.RECEITA_PUBLICA = receita_real
            conferir(erro and "99999999" in erro and not os.path.exists(os.path.join(pub, EL.NOME)),
                     "aborta, diz a skin e não grava nada")

            print("3) Sucesso")
            with contextlib.redirect_stdout(io.StringIO()):
                TY.cmd_skins_publicas(argparse.Namespace(versao=versao))
            vj = json.load(open(os.path.join(pub, "versao.json"), encoding="utf-8"))
            sp = vj.get("skins_publicas") or {}
            arq = os.path.join(pub, EL.NOME)
            conferir(os.path.isfile(arq) and TY.sha256(arq) == sp.get("sha256"), "elements.data público gravado e registrado")
            conferir(sp.get("skins") == [14891, 14887, 14892], f"só as skins públicas ({sp.get('skins')})")
            conferir(not any("nota" in d for d in sp.get("detalhes", [])), "detalhes sem nota")
            conferir(os.path.isfile(os.path.join(pub, "versao.json.bak")), "versao.json anterior guardado em .bak")
            conferir({n: TY._retrato(pub)[n] for n in TY.PACOTES} == antes_pcks, "4 .pck intactos")
            conferir(TY._retrato(pv) == antes_priv, "distribuição com extras intacta")
            ej = json.load(open(os.path.join(pv, "elementos.json"), encoding="utf-8"))
            conferir(sp.get("sha256") != ej["sha256"], "o público não é o elements.data com extras (com o anel)")

            print("4) Segunda execução")
            erro = aborta(versao)
            conferir(erro and "já tem" in erro, "recusada: a versão já tem o elements.data público")
        finally:
            EL.SA.RECEITA_PUBLICA, EL.conferir_base = receita_real, base_real
            TY.TEMA["caminhos"].update(reais)
    real_depois = {n: open(os.path.join(pasta_real, n), "rb").read() for n in real_antes}
    conferir(real_depois == real_antes and sorted(os.listdir(pasta_real)) == real_lista,
             "a v1.0.0 real não foi alterada pelo teste")
    print()
    if falhas:
        print(f"{len(falhas)} falha(s).")
        sys.exit(1)
    print("Todos os testes passaram.")


if __name__ == "__main__":
    main()
