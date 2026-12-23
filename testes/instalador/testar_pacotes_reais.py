"""Testes do motor com cópias dos pacotes reais do servidor (cerca de 2 GB em uma pasta temporária).

    python testar_pacotes_reais.py [--conteudo PASTA] [--versao v1.2.0]

Só lê o cliente do servidor e a distribuição. Compara o resultado com o publicado, entrada por entrada; mata o processo
no meio e confere a recuperação; desfaz e compara os sha256.
"""
import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
import _base  # noqa: E402,F401
import projeto as PJ  # noqa: E402
import camadas as C  # noqa: E402
import conteudo as CT  # noqa: E402
import estado as E  # noqa: E402
import gerar_conteudo as G  # noqa: E402
import precondicoes as P  # noqa: E402
import pck  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def resumo(path, trocas=None):
    """{nome: sha1 do conteúdo} de todas as entradas."""
    r = {}
    with open(path, "rb") as f:
        t = C.Tabela(f)
        for n in t.indice:
            r[n] = hashlib.sha1(C.ler_entrada(f, t, n)).hexdigest()
    for n, d in (trocas or {}).items():
        r[n] = hashlib.sha1(d).hexdigest()
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--conteudo", default=os.path.join(PJ.SAIDA_INSTALADOR, "conteudo"))
    ap.add_argument("--versao", help="versão de distribuicao a comparar (padrão: a do conteúdo montado)")
    ap.add_argument("--servidor", default=G.SERVIDOR)
    a = ap.parse_args()
    ct = CT.Conteudo(a.conteudo)
    if not a.versao:
        with open(os.path.join(a.conteudo, "conteudo.json"), encoding="utf-8") as f:
            a.versao = json.load(f)["versao"]
    dist = os.path.join(PJ.DIST_PUBLICA, a.versao)
    tamanhos = ct.opcoes["minimapa"]["valores"]
    raiz = tempfile.mkdtemp(prefix="yakuza_real_")
    print("pasta:", raiz)
    try:
        j = os.path.join(raiz, "The Classic PW 1.2.6")
        os.makedirs(os.path.join(j, "data"))
        for n in P.PACOTES + ("ElementClient.exe", os.path.join("data", "elements.data")):
            shutil.copy2(os.path.join(a.servidor, n), os.path.join(j, n))
        shutil.copy2(os.path.join(os.path.dirname(a.servidor), "config.ini"), os.path.join(raiz, "config.ini"))

        def shas():
            return {n: E.sha_arquivo(os.path.join(j, n)) for n in P.PACOTES}

        def args(cmd, *mais):
            return [sys.executable, os.path.join(PJ.MOTOR, "motor.py"), cmd, "--jogo", j, "--conteudo", a.conteudo,
                    "--estado", os.path.join(raiz, "estado"), *mais]

        def cli(cmd, *mais):
            t = time.time()
            r = subprocess.run(args(cmd, *mais), capture_output=True)
            li = [json.loads(x) for x in r.stdout.decode("utf-8").splitlines()]
            return li[-1] if li else {"ok": False, "mensagem": r.stderr.decode("utf-8", "replace")}, time.time() - t

        s0 = shas()
        r, t = cli("conferir")
        ok(r["ok"] and not r["confirmar"], f"conferir: {r.get('mensagem', 'sem impedimentos')} ({t:.1f} s)")
        ef = ct.json("gfx/efeitos.json")["efeitos"]
        tudo = {"minimapa": ct.info.get("minimapa_base", "grande"), "gfx": [e["id"] for e in ef], "trees": True}
        srv = resumo(os.path.join(a.servidor, "gfx.pck"))
        r, t = cli("aplicar")
        ok(r["ok"] and {n: v for n, v in shas().items() if n in ("gfx.pck", "trees.pck")} == {n: s0[n] for n in ("gfx.pck", "trees.pck")},
           f"padrão: efeitos e árvores desligados, gfx.pck e trees.pck intactos ({t:.1f} s)")
        r, t = cli("aplicar", "--opcoes", json.dumps(tudo))
        ok(r["ok"], f"instalar em {t:.1f} s {r.get('mensagem', '')}")
        s1 = shas()
        for n in P.PACOTES:
            ok(resumo(os.path.join(j, n)) == resumo(os.path.join(dist, n)),
               f"{n} = publicado, entrada por entrada")
            p = pck.Pck(os.path.join(j, n))
            ok(p.f.seek(0, 2) < pck.LIMITE_PCK, f"{n}: o leitor do projeto abre; {p.f.tell() / 2**20:.0f} MB, abaixo de 2 GB")
            p.close()
        brutos = {e["nome_bruto"].hex(): C.nome_chave(e["nome_bruto"]) for e in ct.indice("gfx.pck")}
        pub = resumo(os.path.join(dist, "gfx.pck"))
        for ids in [[e["id"]] for e in ef] + [[]]:
            r, t = cli("aplicar", "--opcoes", json.dumps(dict(tudo, gfx=ids)))
            nomes = {brutos[n] for e in ef if e["id"] in ids for n in e["arquivos"]}
            ok(r["ok"] and resumo(os.path.join(j, "gfx.pck")) == {k: (pub[k] if k in nomes else srv[k]) for k in set(srv) | nomes},
               f"efeitos {ids or 'nenhum'}: só {len(nomes)} entradas mudam ({t:.1f} s)")
        ok(E.sha_arquivo(os.path.join(j, "gfx.pck")) == s0["gfx.pck"], "nenhum efeito: gfx.pck byte a byte do servidor")
        cli("aplicar", "--opcoes", json.dumps(tudo))
        ok(shas() == s1, "todos os efeitos de novo: igual à instalação")
        base_mini = ct.info.get("minimapa_base", "grande")  # o tamanho que vem nos pacotes da versão
        if base_mini != "grande":
            guardado = {n: open(os.path.join(dist, "minimapa_grande", n), "rb").read() for n in ("map.xml", "minimapdir.tga")}
            ok(all(ct.ler(f"minimapa/grande/{n}") == d for n, d in guardado.items()),
               "grande do instalador = o grande do tema guardado na versão, byte a byte")
        outros = [x for x in tamanhos if x != base_mini]
        for _volta in range(2):
            for tam in outros + [base_mini]:
                r, t = cli("aplicar", "--opcoes", json.dumps(dict(tudo, minimapa=tam)))
                ok(r["ok"], f"minimapa {tam} em {t:.1f} s {r.get('mensagem', '')}")
                if tam != base_mini:
                    tr = {"surfaces.pck": {"surfaces\\ingame\\minimapdir.tga": ct.ler(f"minimapa/{tam}/minimapdir.tga")},
                          "interfaces.pck": {"interfaces\\map.xml": ct.ler(f"minimapa/{tam}/map.xml")}}
                    for n in tr:
                        ok(resumo(os.path.join(j, n)) == resumo(os.path.join(dist, n), tr[n]),
                           f"{n} com o {tam}: só o minimapa difere do publicado")
        # prova do interfaces.pck por diferenças: em cada combinação que mexe nele, o resultado é o publicado com os
        # arquivos das opções por cima (o que o método antigo, do pacote inteiro, gravava)
        import modulos as M
        pub_i = resumo(os.path.join(dist, "interfaces.pck"))
        grupos = ct.opcoes["grupo"]["valores"] if "grupo" in ct.opcoes else [None]
        combos = 0
        for tam in tamanhos:
            for tela in ("", "1920x1080", "1366x768"):
                for grupo in grupos:
                    opc = dict(tudo, minimapa=tam, tela=tela, **({"grupo": grupo} if grupo else {}))
                    r, _t = cli("aplicar", "--opcoes", json.dumps(opc))
                    plano = M.montar_plano(ct, ct.validar_opcoes(opc), j)
                    extra = dict(plano.interfaces_extra)
                    plano.fechar()
                    combos += 1
                    if not (r["ok"] and resumo(os.path.join(j, "interfaces.pck")) == dict(pub_i, **{
                            n: hashlib.sha1(d).hexdigest() for n, d in extra.items()})):
                        ok(False, f"interfaces.pck com minimapa {tam}, tela {tela or '-'}, grupo {grupo}: igual ao método antigo")
        ok(True, f"interfaces.pck por diferenças = método antigo, entrada por entrada, em {combos} combinações")
        cli("aplicar", "--opcoes", json.dumps(tudo))
        ok(shas() == s1, "depois das trocas, igual à instalação")
        r, t = cli("desfazer")
        ok(r["ok"] and shas() == s0, f"desfazer byte a byte em {t:.1f} s {r.get('mensagem', '')}")

        random.seed(1)
        for cmd, dur in (("aplicar", 14.0), ("desfazer", 6.0)):
            for _i in range(4):
                if cmd == "desfazer":
                    cli("aplicar", "--opcoes", json.dumps(tudo))
                antes = shas()
                pr = subprocess.Popen(args(cmd, *(("--opcoes", json.dumps(tudo)) if cmd == "aplicar" else ())), stdout=subprocess.PIPE)
                espera = random.uniform(0.5, dur)
                time.sleep(espera)
                vivo = pr.poll() is None
                pr.kill()
                pr.communicate()
                r, _t = cli("recuperar")
                depois = shas()
                # O processo pode continuar vivo depois de confirmar a transação.
                # Em ambos os casos, confira os bytes e o estado persistido.
                estado, _ = cli("situacao")
                fim = s1 if cmd == "aplicar" else s0
                concluida = depois == fim and bool(estado.get("instalado")) == (cmd == "aplicar")
                intacta = depois == antes and bool(estado.get("instalado")) == (cmd == "desfazer")
                resultado = r.get("recuperado")
                if resultado == "concluida" or not vivo:
                    valido = concluida
                elif resultado == "revertida":
                    valido = intacta
                else:
                    valido = resultado is None and (concluida or intacta)
                ok(r["ok"] and estado["ok"] and valido and not estado.get("trocados"),
                   f"{cmd} em {espera:.1f} s, recuperação {resultado}, concluída={concluida}, intacta={intacta}")
                cli("desfazer")
        ok(shas() == s0, "no fim, igual ao servidor")
        with open(os.path.join(raiz, "config.ini"), "rb") as f1, \
                open(os.path.join(os.path.dirname(a.servidor), "config.ini"), "rb") as f2:
            ok(f1.read() == f2.read(), "config.ini igual ao de antes")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
