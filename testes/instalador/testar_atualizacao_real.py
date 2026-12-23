"""Atualização real de uma versão publicada para a nova (ex.: v1.2.0 -> v1.2.1), sem internet e sem tocar a instalação
do usuário.

    python testar_atualizacao_real.py --de v1.2.0 --para v1.2.1

O programa é montado em uma pasta temporária com as partes reais da release antiga (saida\\instalador\\<de>\\release),
trocando só o Configurador pela compilação de teste (mesmo código, endereço da release trocável) e mantendo a chave
pública verdadeira. A release nova verdadeira (manifesto assinado com a chave verdadeira e as partes) é servida por um
servidor local. O jogo de teste é uma cópia dos pacotes do servidor (cerca de 2 GB). Confere:
- a versão antiga aplica a interface no jogo de teste;
- a atualização confere a assinatura verdadeira, baixa só as partes que mudaram e troca o .exe;
- o programa atualizado tem exatamente os arquivos do manifesto novo, e o estado do jogo fica;
- desfazer depois de atualizar devolve o jogo ao servidor byte a byte;
- aplicar com a versão nova põe no jogo os pacotes publicados dela, e desfazer de novo devolve o servidor.
"""
import argparse
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

sys.dont_write_bytecode = True
import _base  # noqa: E402,F401
import projeto as PJ  # noqa: E402
import atualizacao as AT  # noqa: E402
import conteudo as CT  # noqa: E402
import estado as E  # noqa: E402
import gerar_conteudo as G  # noqa: E402
import nucleo as N  # noqa: E402
import montar as MT  # noqa: E402
import testar_aviso as TA  # noqa: E402  (servidor local da release)
from pck import Pck  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def shas(pasta):
    return {n: E.sha_arquivo(os.path.join(pasta, n)) for n in N.PACOTES}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--de", required=True)
    ap.add_argument("--para", required=True)
    a = ap.parse_args()
    rel_de = os.path.join(MT.SAIDA, a.de, "release")
    rel_para = os.path.join(MT.SAIDA, a.para, "release")
    man_de = json.load(open(os.path.join(rel_de, "atualizacao.json"), encoding="utf-8"))
    man_para = json.load(open(os.path.join(rel_para, "atualizacao.json"), encoding="utf-8"))
    raiz = tempfile.mkdtemp(prefix="yakuza_atual_real_")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), TA.Servidor)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    porta = srv.server_address[1]
    try:
        print(f"1) Programa da {a.de} a partir das partes publicadas")
        app = os.path.join(raiz, "app")
        for parte in man_de["partes"]:
            with zipfile.ZipFile(os.path.join(rel_de, parte)) as z:
                z.extractall(app)
        conf = all(E.sha_arquivo(os.path.join(app, *k.split("/"))) == v["sha256"] for k, v in man_de["arquivos"].items())
        ok(conf and set(AT.arquivos_do_programa(app)) == set(man_de["arquivos"]),
           f"partes da {a.de} extraídas = manifesto da {a.de} ({len(man_de['arquivos'])} arquivos)")
        teste = MT.compilar_configurador(a.de, teste=True)
        for n in ("ConfiguradorYakuza.exe", "ConfiguradorYakuza.exe.config"):
            shutil.copy(os.path.join(teste, n), app)
        ok(open(os.path.join(app, "motor", "chave_atualizacoes.pub")).read().split()[0]
           == open(os.path.join(PJ.MOTOR, "chave_atualizacoes.pub")).read().split()[0],
           "chave pública verdadeira (a release nova é conferida com a assinatura de verdade)")

        print("2) Jogo de teste com a interface da versão antiga")
        jogo = os.path.join(raiz, "The Classic PW 1.2.6")
        for n in N.PACOTES + ("ElementClient.exe", "shaders.pck", os.path.join("data", "elements.data")):
            os.makedirs(os.path.dirname(os.path.join(jogo, n)), exist_ok=True)
            shutil.copy2(os.path.join(G.SERVIDOR, n), os.path.join(jogo, n))
        # O servidor atualizado não é uma origem válida para instalar a v1.2.2 do zero.
        # Só os dois pacotes da interface eram obrigatórios. Para ativar os efeitos
        # no Configurador antigo, gfx.pck e trees.pck precisam da base do servidor.
        legado = a.de == "v1.2.2" and not AT.maior("v1.3.0-beta", a.para)
        if legado:
            for n in ("interfaces.pck", "surfaces.pck"):
                shutil.copy2(os.path.join(PJ.DIST_PUBLICA, a.de, n), os.path.join(jogo, n))
        os.makedirs(os.path.join(jogo, "userdata"))
        with open(os.path.join(jogo, "userdata", "SystemSettings.ini"), "w") as f:
            f.write("[Video]\nRenderWid = 1920\nRenderHei = 1080\nScaleUI = 1\n")
        s0 = shas(jogo)

        def cli(cmd, *mais):
            r = subprocess.run([os.path.join(app, "python", "python.exe"), os.path.join(app, "motor", "motor.py"), cmd,
                                "--jogo", jogo, "--estado", app, *mais], capture_output=True,
                               env={"SYSTEMROOT": os.environ["SYSTEMROOT"], "TEMP": raiz, "TMP": raiz})
            li = r.stdout.decode("utf-8").splitlines()
            return json.loads(li[-1]) if li else {"ok": False, "mensagem": r.stderr.decode("utf-8", "replace")}

        def opcoes():
            ct = CT.Conteudo(os.path.join(app, "conteudo"))
            return ct, {"minimapa": ct.info.get("minimapa_base", "grande"), "gfx": ct.opcoes["gfx"]["valores"], "trees": True}

        ct, tudo = opcoes()
        ok(ct.versao == a.de, f"conteúdo instalado é da {a.de}")
        if legado:
            tudo.update(fundo_habilidades="sombra", fundo_cla="tinta")
        r = cli("aplicar", "--opcoes", json.dumps(tudo))
        s_de = shas(jogo)
        ok(r["ok"] and s_de != s0, f"a {a.de} aplica a interface {r.get('mensagem', '')}")

        if not r["ok"]:
            return 1

        print(f"3) Atualização {a.de} -> {a.para} pela release verdadeira (servidor local)")
        rels = os.path.join(raiz, "rels", a.para)
        os.makedirs(rels)
        for n in os.listdir(rel_para):
            if n == "atualizacao.json" or n == "atualizacao.sig" or n.startswith("parte-"):
                os.link(os.path.join(rel_para, n), os.path.join(rels, n))
        TA.release["pasta"] = os.path.dirname(rels)
        estado_cfg = os.path.join(raiz, "estado")
        os.makedirs(estado_cfg)
        with open(os.path.join(estado_cfg, "configurador.json"), "w") as f:
            f.write('{"atualizacao": "automatica"}')
        env = dict(os.environ, YAKUZA_SITE_TESTE=f"http://127.0.0.1:{porta}/instalador.json", YAKUZA_ESTADO=estado_cfg,
                   YAKUZA_RELEASE_TESTE=f"http://127.0.0.1:{porta}/rel/")

        def atualizar():
            arq = os.path.join(raiz, "r.json")
            if os.path.exists(arq):
                os.remove(arq)
            TA.pedidos.clear()
            t = time.time()
            subprocess.run([os.path.join(app, "ConfiguradorYakuza.exe"), "--atualizar", a.para, arq], env=env, timeout=300)
            return json.load(open(arq, encoding="utf-8")), time.time() - t

        d, t = atualizar()
        partes = sorted({x[0].split("/")[-1] for x in TA.pedidos if "/parte-" in x[0]})
        mudaram = sorted(p for p in man_para["partes"]
                         if p not in man_de["partes"] or man_para["partes"][p] != man_de["partes"][p])
        ok(d["ok"] and d["aplicada"], f"atualizada em {t:.0f} s ({d.get('mensagem')}{d.get('mensagem_troca') or ''})")
        ok(partes == mudaram, f"baixou só as partes que mudaram: {partes}")
        ok(d["exe"], "o Configurador foi trocado (a versão vai compilada nele)")
        # logo depois da troca: o .exe é o verdadeiro da versão nova (o antigo virou .old, apagado na próxima abertura)
        prog = AT.arquivos_do_programa(app)
        prog.pop("ConfiguradorYakuza.exe.old", None)
        dif = [k for k, v in man_para["arquivos"].items() if k not in prog or E.sha_arquivo(prog[k]) != v["sha256"]]
        ok(not dif and set(prog) == set(man_para["arquivos"]),
           f"programa atualizado = manifesto da {a.para}, arquivo por arquivo" + (f" (diferem: {dif[:5]})" if dif else ""))
        # a abertura seguinte: o .exe verdadeiro não tem o modo de teste sem janela; a compilação de teste da versão
        # nova (mesmo código) faz o papel dele
        teste = MT.compilar_configurador(a.para, teste=True)
        for n in ("ConfiguradorYakuza.exe", "ConfiguradorYakuza.exe.config"):
            shutil.copy(os.path.join(teste, n), app)
        d2, _t = atualizar()
        ok(not d2["ok"] and not os.path.exists(os.path.join(app, "ConfiguradorYakuza.exe.old"))
           and not [x for x in TA.pedidos if "/parte-" in x[0]],
           f"na abertura seguinte as sobras somem e a mesma versão não é baixada de novo ({d2.get('mensagem')})")
        ct, tudo = opcoes()
        ok(ct.versao == a.para, f"conteúdo instalado agora é da {a.para}")

        print("4) Jogo depois da atualização")
        r = cli("situacao")
        if legado:
            op = r.get("opcoes") or {}
            ok("fundo_habilidades" not in op and op.get("fundo_cla") == "tinta",
               "preferências compatíveis preservadas após a atualização")
        ok(r.get("instalado") and shas(jogo) == s_de, "o estado do jogo continua (interface antiga ainda aplicada, nada mexido)")
        r = cli("desfazer")
        ok(r["ok"] and shas(jogo) == s0, f"desfazer depois de atualizar: jogo igual à cópia inicial, byte a byte {r.get('mensagem', '')}")
        if legado:
            # Desfazer devolve os avulsos antigos. Simule a reposição pelo launcher
            # antes de aplicar a beta, sem confundir restauração com atualização.
            for n in ("interfaces.pck", "surfaces.pck"):
                shutil.copy2(os.path.join(G.SERVIDOR, n), os.path.join(jogo, n))
            s0 = shas(G.SERVIDOR)
            ok(shas(jogo) == s0, "launcher simulado: base atual do servidor conferida")
        r = cli("aplicar", "--opcoes", json.dumps(tudo))
        ok(r["ok"] and shas(jogo) != s0, f"a {a.para} aplica a interface {r.get('mensagem', '')}")
        pub = os.path.join(PJ.DIST_PUBLICA, a.para, "surfaces.pck")
        if os.path.isfile(pub):
            with Pck(os.path.join(jogo, "surfaces.pck")) as j, Pck(pub) as p:
                amostra = [n for n in p.names() if "procbar" in n.lower()] or p.names()[:20]
                iguais = all(j.read_name(n) == p.read_name(n) for n in amostra)
            ok(iguais, f"no jogo, as texturas de amostra ({len(amostra)}) são as publicadas na {a.para}")
        r = cli("desfazer")
        ok(r["ok"] and shas(jogo) == s0, "desfazer de novo: jogo igual ao servidor atualizado")
    finally:
        srv.shutdown()
        shutil.rmtree(raiz, ignore_errors=True)
    print()
    print("FALHAS: " + str(len(falhas)) if falhas else "TUDO CERTO")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
