"""Teste de ponta a ponta do .exe, em uma pasta temporária com cópias dos pacotes do servidor (cerca de 2 GB).

    python testar_instalador.py

Compila do pacote montado (saida\\pacote) um .exe de teste, com identificação própria, para não mexer na instalação do
usuário.

Instala em silêncio em uma pasta temporária, aplica com o motor instalado (Python embutido), troca os tamanhos, repara,
atualiza sobre ele mesmo, desfaz e desinstala, comparando com o cliente do servidor byte a byte.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
sys.path.insert(0, INST)
sys.path.insert(0, os.path.dirname(INST))  # yakuza-pw (projeto.py)
sys.path.insert(0, os.path.join(INST, "motor"))
import _base  # noqa: E402,F401
import projeto as PJ  # noqa: E402
import conteudo as CT  # noqa: E402
import estado as E  # noqa: E402
import gerar_conteudo as G  # noqa: E402
import nucleo as N  # noqa: E402
import radar as R  # noqa: E402
import montar as MT  # noqa: E402
from testar_pacotes_reais import resumo  # noqa: E402

DIST = PJ.DIST_PUBLICA
falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def shas(pasta):
    return {n: E.sha_arquivo(os.path.join(pasta, n)) for n in N.PACOTES}


def main():
    raiz = tempfile.mkdtemp(prefix="yakuza_inst_")
    JOGO = os.path.join(raiz, "The Classic PW 1.2.6")
    for n in N.PACOTES + ("ElementClient.exe", "shaders.pck", os.path.join("data", "elements.data")):
        os.makedirs(os.path.dirname(os.path.join(JOGO, n)), exist_ok=True)
        shutil.copy2(os.path.join(G.SERVIDOR, n), os.path.join(JOGO, n))
    os.makedirs(os.path.join(JOGO, "userdata"))
    with open(os.path.join(JOGO, "userdata", "SystemSettings.ini"), "w") as f:
        f.write("[Video]\nRenderWid = 1920\nRenderHei = 1080\nScaleUI = 1\n")
    cfg = os.path.join(raiz, "config.ini")
    shutil.copy2(os.path.join(os.path.dirname(G.SERVIDOR), "config.ini"), cfg)
    s0 = shas(JOGO)
    cfg0 = open(cfg, "rb").read()
    outros = [os.path.join(JOGO, "ElementClient.exe"), os.path.join(JOGO, "data", "elements.data"), os.path.join(JOGO, "shaders.pck")]
    outros0 = [E.sha_arquivo(p) for p in outros]
    versao = E.ler_json(os.path.join(MT.PACOTE, "conteudo", "conteudo.json"))["versao"]
    r = subprocess.run([MT.ISCC, "/Qp", f"/DVersao={versao}", f"/DPacote={MT.PACOTE}", f"/DSaida={raiz}", "/DNome=teste",
                        "/DTeste=1", os.path.join(INST, "instalador.iss")], capture_output=True)
    if r.returncode:
        sys.exit(r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace"))
    exe = os.path.join(raiz, "teste.exe")
    app = os.path.join(raiz, "app")
    env = dict(os.environ, YAKUZA_ESTADO=app)
    ct = None

    def cli(cmd, *mais):
        t = time.time()
        r = subprocess.run([os.path.join(app, "python", "python.exe"), os.path.join(app, "motor", "motor.py"), cmd,
                            "--jogo", JOGO, "--estado", app, *mais], capture_output=True,
                           env={"SYSTEMROOT": os.environ["SYSTEMROOT"], "TEMP": raiz, "TMP": raiz})
        li = r.stdout.decode("utf-8").splitlines()
        return (json.loads(li[-1]) if li else {"ok": False, "mensagem": r.stderr.decode("utf-8", "replace")}), time.time() - t

    def instalar():
        t = time.time()
        r = subprocess.run([exe, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/DIR={app}", "/TASKS="], env=env)
        return r.returncode, time.time() - t
    try:
        rc, t = instalar()
        ok(rc == 0 and os.path.isfile(os.path.join(app, "ConfiguradorYakuza.exe")), f"instalador em silêncio ({t:.0f} s)")
        ok(not glob.glob(os.path.join(app, "python", "_socket*")) and not glob.glob(os.path.join(app, "python", "_ssl*")),
           "o motor vai sem módulos de rede: não há como baixar nada")
        ok(os.path.getsize(exe) < 250e6, f"{os.path.getsize(exe) / 1e6:.0f} MB (limite 250)")
        ct = CT.Conteudo(os.path.join(app, "conteudo"))
        ver = os.path.join(DIST, ct.versao)
        r, t = cli("conferir")
        ok(r["ok"] and not r["confirmar"], f"conferir ({t:.1f} s) {r.get('mensagem', '')}")
        base_mini = ct.info.get("minimapa_base", "grande")  # o tamanho que vem nos pacotes da versão
        tudo = {"minimapa": base_mini, "gfx": ct.opcoes["gfx"]["valores"], "trees": True}
        r, t = cli("aplicar", "--opcoes", json.dumps(tudo))
        ok(r["ok"], f"instalar com o Python embutido em {t:.1f} s {r.get('mensagem', '')}")
        ok(all(resumo(os.path.join(JOGO, n)) == resumo(os.path.join(ver, n)) for n in N.PACOTES),
           "quatro pacotes = publicados, entrada por entrada")
        ok([E.sha_arquivo(p) for p in outros] == outros0, "ElementClient.exe e elements.data não mudam ao instalar")
        tela = cli("situacao")[0]["tela_do_jogo"] or ""
        pos = {}
        for tam in ("original", "compacto", "grande"):
            r, t = cli("aplicar", "--opcoes", json.dumps(dict(tudo, minimapa=tam, tela=tela)))
            base = {"interfaces\\map.xml": None}
            with open(os.path.join(ver, "interfaces.pck"), "rb") as f:
                import camadas as C
                base = C.ler_entrada(f, C.Tabela(f), "interfaces\\map.xml")
            mapa = base if tam == base_mini else ct.ler(f"minimapa/{tam}/map.xml")
            if tela:
                mapa = R.ajustar_mapa(mapa, *map(int, tela.split("x")))
            tr = {"interfaces.pck": {"interfaces\\map.xml": mapa}}
            if tam != base_mini:
                tr["surfaces.pck"] = {"surfaces\\ingame\\minimapdir.tga": ct.ler(f"minimapa/{tam}/minimapdir.tga")}
            ok(r["ok"] and all(resumo(os.path.join(JOGO, n)) == resumo(os.path.join(ver, n), tr.get(n))
                               for n in ("interfaces.pck", "surfaces.pck")),
               f"{tam} na tela {tela or 'sem escala'}: só o minimapa difere do publicado ({t:.1f} s)")
            pos[tam] = shas(JOGO)
        r, t = cli("aplicar", "--opcoes", json.dumps({**tudo, "minimapa": base_mini, "tela": tela, "aneis": 2, "bestas": [14891, 14887, 14892]}))
        ok(r["ok"] and E.sha_arquivo(outros[0]) == outros0[0] and E.sha_arquivo(outros[1]) != outros0[1]
           and len(glob.glob(os.path.join(JOGO, "gfx", "**", "*.*"), recursive=True)) == 10, f"anéis e bestas com o Python embutido ({t:.1f} s)")
        r, t = cli("aplicar", "--opcoes", json.dumps({**tudo, "minimapa": base_mini, "tela": tela}))
        ok([E.sha_arquivo(p) for p in outros] == outros0 and shas(JOGO) == pos[base_mini] and not os.path.exists(os.path.join(JOGO, "gfx")),
           "desligar anéis e bestas volta byte a byte")
        shutil.copy2(os.path.join(G.SERVIDOR, "trees.pck"), os.path.join(JOGO, "trees.pck"))
        ok(cli("situacao")[0]["trocados"] == ["trees.pck"], "nota que o trees.pck foi reposto pelo launcher")
        r, _t = cli("reparar")
        ok(r["alterados"] == ["trees.pck"] and shas(JOGO) == pos[base_mini], "reparar reaplica só o que falta")
        rc, t = instalar()
        r, _t = cli("situacao")
        ok(rc == 0 and r["instalado"] and r["opcoes"]["minimapa"] == base_mini and not r["trocados"],
           "instalar o programa por cima mantém o estado e as opções")
        r, t = cli("desfazer")
        ok(r["ok"] and shas(JOGO) == s0 and open(cfg, "rb").read() == cfg0, f"desfazer byte a byte, com o config.ini ({t:.1f} s)")
        # desinstalar com a interface no jogo: desfaz antes de remover
        cli("aplicar", "--opcoes", '{"minimapa": "grande", "aneis": 30, "bestas": [14887], "grupo": "dragao"}')
        un = os.path.join(app, "unins000.exe")
        subprocess.run([un, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], env=env)
        for _i in range(60):  # o desinstalador continua em um processo temporário
            if not os.path.exists(un):
                break
            time.sleep(1)
        time.sleep(2)
        ok(shas(JOGO) == s0 and open(cfg, "rb").read() == cfg0 and [E.sha_arquivo(p) for p in outros] == outros0
           and not os.path.exists(os.path.join(JOGO, "gfx")), "desinstalar em silêncio desfaz a interface no jogo")
        ok(not os.path.exists(app) or not os.listdir(app), "desinstalar não deixa arquivos "
           + str(os.listdir(app) if os.path.exists(app) else ""))
    finally:
        if os.path.exists(os.path.join(app, "unins000.exe")):
            subprocess.run([os.path.join(app, "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES"], env=env)
            time.sleep(10)
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
