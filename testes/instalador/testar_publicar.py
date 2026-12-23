"""Testes da conferência de publicação e da busca de dados pessoais, em pasta temporária. Nada é enviado.

    python testar_publicar.py
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import montar as MT  # noqa: E402  (põe o motor no caminho)
import avulsos as AV  # noqa: E402
import testar_motor as TM  # noqa: E402  (grava pacotes pequenos de teste)
import publicar as P  # noqa: E402
import projeto as PJ  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg)
    if not cond:
        falhas.append(msg)


class Cena:
    def __init__(self, raiz):
        self.n = 0
        self.raiz = raiz

    def nova(self, exe=b"programa", edicao="publica", pessoais=True, versao="v1.1.9", fonte=None):
        self.n += 1
        self.saida = os.path.join(self.raiz, f"s{self.n}")
        os.makedirs(self.saida)
        self.montar(exe, edicao, pessoais, versao, fonte)
        return self

    def montar(self, exe, edicao="publica", pessoais=True, versao="v1.1.9", fonte=None):
        p = os.path.join(self.saida, f"Instalador-Yakuza-{versao}.exe")
        with open(p, "wb") as f:
            f.write(exe)
        with open(p[:-4] + ".relatorio.json", "w", encoding="utf-8") as f:
            json.dump({"versao": versao, "edicao": edicao, "sha256": P._sha(p), "montado_em": "2026-12-01T10:00:00",
                       "arquivos": {"ConfiguradorYakuza.exe": "c" * 64},
                       "dados_pessoais": {"conferido": pessoais}, **({"fonte": fonte} if fonte else {})}, f)

    def conferir(self, versao="v1.1.9"):
        return P.conferir(versao, self.saida)


def erro(f):
    try:
        f()
        return ""
    except P.ErroPublicacao as ex:
        return str(ex)


def proveniencia(raiz, c):
    repo = os.path.join(raiz, "repo")
    os.makedirs(repo)
    env = dict(os.environ, GIT_AUTHOR_NAME="Teste", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="Teste",
               GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_NOSYSTEM="1")

    def git(*args):
        return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=repo, env=env, capture_output=True,
                              text=True, check=True).stdout.strip()
    git("init", "-q", "-b", "main")
    with open(os.path.join(repo, ".gitignore"), "w") as f:
        f.write("ignorado/\n")
    with open(os.path.join(repo, "a.py"), "w") as f:
        f.write("a = 1\n")
    git("add", "-A")
    git("commit", "-q", "-m", "primeiro")
    c1 = git("rev-parse", "HEAD")
    f0 = MT.fonte_do_codigo(repo)
    ok(f0 == {"commit": c1, "limpa": True}, "montagem de commit limpo: fonte com o commit e limpa")
    os.makedirs(os.path.join(repo, "ignorado"))
    open(os.path.join(repo, "ignorado", "x"), "w").write("x")
    ok(MT.fonte_do_codigo(repo)["limpa"], "arquivo ignorado não suja a árvore")
    open(os.path.join(repo, "novo.py"), "w").write("b = 2\n")
    ok(not MT.fonte_do_codigo(repo)["limpa"], "arquivo novo fora do .gitignore suja a árvore")
    os.remove(os.path.join(repo, "novo.py"))
    open(os.path.join(repo, "a.py"), "w").write("a = 2\n")
    ok(not MT.fonte_do_codigo(repo)["limpa"], "mudança fora de commit suja a árvore")
    ok(not MT.fonte_conferida(f0, repo)["limpa"], "árvore que mudou durante a montagem fica marcada")
    git("checkout", "-q", "--", "a.py")
    ok(MT.fonte_conferida(f0, repo) == f0, "árvore igual no começo e no fim: fonte conferida")

    rev = os.path.join(raiz, "revisoes_fonte")
    zeros = dict.fromkeys(P.SEVERIDADES, 0)
    P.conferir_atualizacao, antigo = (lambda *a, **k: None), P.conferir_atualizacao
    try:
        c.nova(versao="v1.2.2", fonte={"commit": c1, "limpa": False})
        ok("commit limpo" in erro(lambda: P.conferir("v1.2.2", c.saida, None)), "a partir da v1.2.2: árvore suja reprova")
        c.nova(versao="v1.2.2")
        ok("commit limpo" in erro(lambda: P.conferir("v1.2.2", c.saida, None)), "a partir da v1.2.2: sem fonte reprova")
        ok(erro(lambda: P.conferir("v1.2.1", c.nova(versao="v1.2.1", fonte={"commit": c1, "limpa": False}).saida, None)) == "",
           "antes da v1.2.2 a fonte não é exigida")
        c.nova(versao="v1.2.2", fonte={"commit": c1, "limpa": True})
        ok("crítico ou alto" in erro(lambda: P.registrar_revisao("v1.2.2", "2026-12-04", c.saida, rev, {**zeros, "alta": 1}))
           and not os.path.exists(os.path.join(rev, "v1.2.2.json")), "item alto pendente: não grava nenhum registro")
        arq = P.registrar_revisao("v1.2.2", "2026-12-04", c.saida, rev, {**zeros, "media": 1})
        ok(json.load(open(arq, encoding="utf-8")).get("commit") == c1, "registrar-revisao grava o commit da montagem")
        ok(sorted(json.load(open(arq, encoding="utf-8"))) == ["aprovado", "commit", "data", "sha256", "versao"],
           "registro público só com versão, SHA-256, commit, data e aprovação (sem contagem)")
        ok(P.conferir("v1.2.2", c.saida, rev)["commit"] == c1, "commit limpo e revisado: aprova")
        sha = P._sha(os.path.join(c.saida, "Instalador-Yakuza-v1.2.2.exe"))
        r = json.load(open(arq, encoding="utf-8"))
        json.dump(dict(r, commit="f" * 40), open(arq, "w", encoding="utf-8"))
        ok("outro commit" in erro(lambda: P.conferir("v1.2.2", c.saida, rev)), "revisão de outro commit reprova")
        json.dump(r, open(arq, "w", encoding="utf-8"))
        ok(P.conferir_revisao("v1.2.2", sha, rev, c1) is None, "revisão do mesmo commit passa")
        # tag no commit da montagem, mesmo com commits depois dele (site, documentação)
        open(os.path.join(repo, "b.py"), "w").write("b = 1\n")
        git("add", "-A")
        git("commit", "-q", "-m", "documentação")
        commit, criada = P.criar_tag("v1.2.2", c.saida, rev, cwd=repo)
        ok(criada and commit == c1 and git("rev-parse", "v1.2.2^{commit}") == c1
           and git("cat-file", "-t", "v1.2.2") == "tag", "tag anotada criada no commit da montagem, não no HEAD")
        ok(P.criar_tag("v1.2.2", c.saida, rev, cwd=repo) == (c1, False), "tag já no commit certo: nada muda")
        git("tag", "-d", "v1.2.2")
        git("tag", "v1.2.2", "HEAD")
        ok("não é movida" in erro(lambda: P.criar_tag("v1.2.2", c.saida, rev, cwd=repo))
           and git("rev-parse", "v1.2.2^{commit}") != c1, "tag existente em outro commit: recusa e não move")
        c.nova(versao="v1.2.2", fonte={"commit": "e" * 40, "limpa": True})
        json.dump(dict(r, commit="e" * 40, sha256=P._sha(os.path.join(c.saida, "Instalador-Yakuza-v1.2.2.exe"))),
                  open(arq, "w", encoding="utf-8"))
        git("tag", "-d", "v1.2.2")
        ok("não existe neste clone" in erro(lambda: P.criar_tag("v1.2.2", c.saida, rev, cwd=repo)),
           "commit que não está no clone: nenhuma tag")
    finally:
        P.conferir_atualizacao = antigo


def avulsos(raiz):
    repo, dist, rev = (os.path.join(raiz, n) for n in ("repo_av", "dist_av", "revisoes_av"))
    os.makedirs(repo)
    os.makedirs(os.path.join(dist, "v1.2.3"))
    env = dict(os.environ, GIT_AUTHOR_NAME="Teste", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="Teste",
               GIT_COMMITTER_EMAIL="t@example.invalid")
    os.environ.update({k: env[k] for k in env if k.startswith("GIT_")})

    def git(*args):
        return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=repo, env=env, capture_output=True,
                              text=True, check=True).stdout.strip()
    git("init", "-q", "-b", "main")
    with open(os.path.join(repo, "a.py"), "w") as f:
        f.write("a = 1\n")
    git("add", "-A")
    git("commit", "-q", "-m", "um")
    c1 = git("rev-parse", "HEAD")
    pacotes = {}
    for n in ("surfaces.pck", "interfaces.pck"):
        p = os.path.join(dist, "v1.2.3", n)
        with open(p, "wb") as f:
            f.write(n.encode())
        pacotes[n] = {"sha256": P._sha(p)}
    with open(os.path.join(dist, "v1.2.3", "versao.json"), "w") as f:
        json.dump({"pacotes": pacotes}, f)

    def aprovar(arquivos=tuple(pacotes)):
        return P.registrar_avulsos("v1.2.3", "2026-12-19", arquivos, dist, rev, repo)
    with open(os.path.join(repo, "novo.py"), "w") as f:
        f.write("b = 1\n")
    ok("fora de commit" in erro(aprovar) and not os.path.exists(os.path.join(rev, "v1.2.3.json")),
       "árvore suja: aprovação recusada, sem registro")
    os.remove(os.path.join(repo, "novo.py"))
    ok("não é um arquivo" in erro(lambda: aprovar(("gfx.pck",))), "arquivo fora do registro da versão: recusa")
    r = json.load(open(aprovar(), encoding="utf-8"))
    ok(r == {"versao": "v1.2.3", "tipo": "avulsos", "arquivos": {n: p["sha256"] for n, p in pacotes.items()},
             "commit": c1, "data": "2026-12-19", "aprovado": True}, "registro com o SHA-256 de cada arquivo e o commit")
    ok(P.criar_tag("v1.2.3", revisoes=rev, cwd=repo, dist=dist) == (c1, True)
       and git("rev-parse", "v1.2.3^{commit}") == c1, "tag no commit aprovado, sem instalador")
    with open(os.path.join(dist, "v1.2.3", "interfaces.pck"), "ab") as f:
        f.write(b"!")
    ok("não confere" in erro(lambda: P.criar_tag("v1.2.3", revisoes=rev, cwd=repo, dist=dist)),
       "arquivo mudado depois da aprovação: recusa")


def avulsos_da_versao(raiz):
    """Desde a v1.3.0-beta2 a release leva o .exe, a atualização e os dois arquivos avulsos; nada além disso."""
    ok(not P.leva_avulsos("v1.3.0-beta") and not P.leva_avulsos("v1.2.2") and P.leva_avulsos("v1.3.0-beta2")
       and P.leva_avulsos("v1.3.0"), "avulsos junto do instalador só a partir da v1.3.0-beta2")
    prog = os.path.join(raiz, "programa")
    for rel, dados in (("ConfiguradorYakuza.exe", b"MZ"), ("motor/motor.py", b"print(1)")):
        os.makedirs(os.path.dirname(os.path.join(prog, rel)), exist_ok=True)
        open(os.path.join(prog, rel), "wb").write(dados)
    semente = os.urandom(32)
    chave = P.AT.ED.chave_publica(semente)

    def release_de(versao, extras=()):
        pasta = os.path.join(raiz, "release_" + versao)
        shutil.rmtree(pasta, ignore_errors=True)
        m = P.AT.gerar(prog, versao, "v1.2.0", semente, pasta)
        exe = b"instalador"
        open(os.path.join(pasta, f"Instalador-Yakuza-{versao}.exe"), "wb").write(exe)
        rel = {"atualizacao": {"manifesto_sha256": P._sha(os.path.join(pasta, P.AT.MANIFESTO))},
               "arquivos": {k: a["sha256"] for k, a in m["arquivos"].items()}}
        for n in extras:
            dados = f"conteudo de {n}".encode()
            open(os.path.join(pasta, n), "wb").write(dados)
        rel["avulsos"] = {n: {"tamanho": len(f"conteudo de {n}".encode()),
                              "sha256": hashlib.sha256(f"conteudo de {n}".encode()).hexdigest()}
                          for n in P.AVULSOS_DA_VERSAO}
        sha = hashlib.sha256(exe).hexdigest()
        return pasta, lambda r=rel, v=versao: P.conferir_atualizacao(v, r, sha, pasta, chave)

    pasta, conferir = release_de("v1.3.0-beta2", P.AVULSOS_DA_VERSAO)
    ok(erro(conferir) == "", "instalador, atualização e os avulsos: aprova")
    for n in ("shaders.pck", "elements.data", "segredo.yakext"):
        _p, conferir = release_de("v1.3.0-beta2", (*P.AVULSOS_DA_VERSAO, n))
        ok("não permitidos" in erro(conferir) and n in erro(conferir), f"{n} na release: recusa e diz qual é")
    pasta, conferir = release_de("v1.3.0-beta2", ("interfaces.pck",))
    ok("surfaces.pck" in erro(conferir), "falta um avulso: recusa")
    pasta, conferir = release_de("v1.3.0-beta2", P.AVULSOS_DA_VERSAO)
    open(os.path.join(pasta, "surfaces.pck"), "ab").write(b"!")
    ok("surfaces.pck" in erro(conferir), "avulso diferente do conferido na montagem: recusa")
    ok("não registrou" in erro(lambda: P.conferir_avulsos_da_versao({}, pasta)), "montagem sem o registro dos avulsos: recusa")
    _p, conferir = release_de("v1.3.0-beta", P.AVULSOS_DA_VERSAO)
    ok("não permitidos" in erro(conferir), "a v1.3.0-beta continua sem avulsos")


def conteudo_dos_avulsos(raiz):
    """Dado pessoal e marca privada dentro das entradas; o que o servidor já traz não é marca privada."""
    srv, dist = os.path.join(raiz, "srv_pck"), os.path.join(raiz, "dist_pck")
    os.makedirs(srv)
    os.makedirs(dist)
    servidor = {"interfaces.pck": {r"interfaces\ping.xml": b"<ping>farol</ping>", r"interfaces\a.xml": b"<a/>"},
                "surfaces.pck": {r"surfaces\ping\farol.tga": b"textura"},
                "gfx.pck": {r"gfx\a.gfx": b"efeito"}, "trees.pck": {r"trees\a.spt": b"arvore"}}
    for n, itens in servidor.items():
        TM.gravar_pck(os.path.join(srv, n), itens)
    proibidos = {"extra": ("farol", "segredo_extra")}

    def achar(trocas):
        for n, itens in servidor.items():
            TM.gravar_pck(os.path.join(dist, n), {**itens, **trocas.get(n, {})})
        return AV.achados_no_conteudo(dist, ["fulano"], proibidos, srv)

    ok(achar({"interfaces.pck": {r"interfaces\ping.xml": b"<ping cor='1'>FAROL</ping>"}}) == [],
       "marca que a entrada do servidor já traz: não conta, mesmo com a janela redesenhada")
    for nome, trocas, trecho in (
            ("marca numa entrada que o servidor não tinha", {r"interfaces\novo.xml": b"farol"}, "novo.xml"),
            ("marca acrescentada a uma entrada do servidor", {r"interfaces\a.xml": "segredo_extra".encode("utf-16-le")},
             "a.xml"),
            ("dado pessoal, mesmo numa entrada do servidor", {r"interfaces\ping.xml": b"<ping>farol Fulano</ping>"},
             "termo pessoal")):
        achados = achar({"interfaces.pck": trocas})
        ok(len(achados) == 1 and trecho in achados[0] and "fulano" not in achados[0].lower(), f"{nome}: recusa")


def main():
    raiz = tempfile.mkdtemp(prefix="yakuza_pub_")
    try:
        c = Cena(raiz)
        print("1) Conferência")
        d = P.conferir("v1.1.9", c.nova().saida)
        p = os.path.join(c.saida, "Instalador-Yakuza-v1.1.9.exe")
        ok(d == {"versao": "v1.1.9", "nome": os.path.basename(p), "tamanho": 8, "sha256": P._sha(p), "data": "2026-12-01"},
           "montagem certa: aprova e dá os dados da página")
        ok("edição pública" in erro(lambda: c.nova(edicao="completa").conferir()), "edição completa: recusada")
        ok("dados pessoais" in erro(lambda: c.nova(pessoais=False).conferir()), "sem conferência de dados pessoais: recusa")
        c.nova()
        with open(os.path.join(c.saida, "Instalador-Yakuza-v1.1.9.exe"), "ab") as f:
            f.write(b"!")
        ok("não confere" in erro(c.conferir), ".exe diferente do relatório: recusa")
        ok("não está montado" in erro(lambda: c.conferir("v9.9.9")), "versão não montada")
        ok("pacotes de atualização" in erro(lambda: c.nova(versao="v1.2.0").conferir("v1.2.0")),
           "a partir da v1.2.0: sem os pacotes de atualização, recusa")
        ok("inválida" in erro(lambda: c.conferir("../x")), "versão inválida")
        print("1b) Revisão de segurança")
        rev = os.path.join(raiz, "revisoes")
        c.nova(versao="v1.2.0")
        sha = P._sha(os.path.join(c.saida, "Instalador-Yakuza-v1.2.0.exe"))
        zeros = dict.fromkeys(P.SEVERIDADES, 0)
        ok("Falta a revisão" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "sem registro: recusa")

        def gravar_rev(**muda):
            os.makedirs(rev, exist_ok=True)
            r = {"versao": "v1.2.0", "sha256": sha, "data": "2026-12-02", "encontrados": zeros, "em_aberto": zeros,
                 "aprovado": True, **muda}
            with open(os.path.join(rev, "v1.2.0.json"), "w", encoding="utf-8") as f:
                json.dump(r, f)
        gravar_rev()
        ok(erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)) == "", "aprovada para este .exe: passa")
        gravar_rev(sha256="0" * 64)
        ok("outro .exe" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "remontou (SHA-256 novo): a aprovação antiga não vale")
        gravar_rev(em_aberto={**zeros, "alta": 1})
        ok("crítico ou alto" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "item alto pendente: recusa")
        gravar_rev(aprovado=False)
        ok("não foi aprovada" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "sem a aprovação do usuário: recusa")
        gravar_rev(em_aberto={"critica": 0})
        ok("inválido" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "registro incompleto: recusa")
        with open(os.path.join(rev, "v1.2.0.json"), "w", encoding="utf-8") as f:
            json.dump({"versao": "v1.2.0", "sha256": sha, "data": "2026-12-04", "aprovado": True}, f)
        ok("inválido" in erro(lambda: P.conferir_revisao("v1.2.0", sha, rev)), "registro sem contagem e sem commit: recusa")
        real = PJ.REVISOES
        ok(erro(lambda: P.conferir_revisao("v1.2.1", json.load(open(os.path.join(real, "v1.2.1.json")))["sha256"], real)) == "",
           "registro da v1.2.1, com a contagem, continua valendo")
        os.remove(os.path.join(rev, "v1.2.0.json"))
        P.conferir_atualizacao, antigo = (lambda *a, **k: None), P.conferir_atualizacao
        try:
            ok("Falta a revisão" in erro(lambda: P.conferir("v1.2.0", c.saida, rev)), "conferir: a v1.2.0 exige a revisão")
            ok(erro(lambda: P.conferir("v1.1.9", c.nova().saida, rev)) == "", "versões anteriores à v1.2.0 não exigem")
            c.nova(versao="v1.2.0")
            ok("crítico ou alto" in erro(lambda: P.registrar_revisao("v1.2.0", "2026-12-02", c.saida, rev, {**zeros, "critica": 1})),
               "não grava aprovação com item crítico")
            ok("commit" in erro(lambda: P.registrar_revisao("v1.2.0", "2026-12-02", c.saida, rev)),
               "montagem sem o commit de origem: não grava a aprovação")
        finally:
            P.conferir_atualizacao = antigo
        print("1c) Proveniência: commit limpo, revisão e tag no mesmo commit")
        proveniencia(raiz, c)
        print("1d) Release só de avulsos")
        avulsos(raiz)
        print("1e) Arquivos avulsos junto do instalador")
        avulsos_da_versao(raiz)
        conteudo_dos_avulsos(raiz)
        print("2) Dados pessoais")
        termos = MT.termos_pessoais()
        pai = os.path.dirname(MT.PJ.RAIZ).lower()
        ok(os.environ["USERNAME"].lower() in termos and
           (os.path.basename(pai) in termos or pai in termos), "termos do PC entram sozinhos")
        d = os.path.join(raiz, "pacote")
        from unittest.mock import patch
        with patch.object(MT.PJ, "RAIZ", os.path.join(raiz, "interface", "tema")):
            teste = MT.termos_pessoais()
            caminho = os.path.dirname(MT.PJ.RAIZ).lower()
            ok(caminho in teste and caminho.replace("\\", "/") in teste,
               "pasta de nome comum preserva a busca pelos caminhos locais")
        os.makedirs(os.path.join(d, "motor"))
        os.makedirs(os.path.join(d, "python"))

        def gravar(rel, dados):
            with open(os.path.join(d, rel), "wb") as f:
                f.write(dados)
        gravar("motor/a.py", b"print('nada aqui')")
        gravar("python/x.dll", b"Fulano De Tal")  # oficial, conferido por SHA-256: fora da busca
        ok(MT.dados_pessoais(d, ["fulano de tal"]) == [], "pacote limpo; arquivos oficiais do Python ficam de fora")
        gravar("motor/a.py", b"autor = 'FULANO de Tal'")
        r = MT.dados_pessoais(d, ["fulano de tal"])
        ok(len(r) == 1 and "a.py" in r[0] and "fulano" not in r[0].lower(), "achado em ASCII; a mensagem diz o arquivo, sem repetir o dado")
        gravar("motor/a.py", "Fulano de Tal".encode("utf-16-le"))
        ok(len(MT.dados_pessoais(d, ["fulano de tal"])) == 1, "achado em UTF-16")
        gravar("motor/a.py", b"ok")
        os.makedirs(os.path.join(d, "motor", "fulano de tal"))
        gravar("motor/fulano de tal/b.txt", b"ok")
        ok(len(MT.dados_pessoais(d, ["fulano de tal"])) == 1, "achado no nome da pasta")
        shutil.rmtree(os.path.join(d, "motor", "fulano de tal"))
        ok(MT.dados_pessoais(MT.PACOTE, termos) == [] if os.path.isdir(MT.PACOTE) else True, "pacote real sem dados pessoais")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
