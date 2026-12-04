"""Testes do vigia (publicar.py vigiar), com a API, as releases e o site num servidor local e repositórios git de teste.
Nada é acessado na internet: os endereços do vigia são trocados só aqui.

    python testar_vigia.py
"""
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
sys.path.insert(0, INST)
sys.path.insert(0, os.path.join(INST, "motor"))
import vigia as V  # noqa: E402
import atualizacao as AT  # noqa: E402
import ed25519 as ED  # noqa: E402

falhas = []
SEMENTE = bytes(range(3, 35))
TAG = "v1.2.2"
estado = {"releases": [], "arquivos": {}, "site": {}, "protegida": True, "tags": "active"}
ENV = dict(os.environ, GIT_AUTHOR_NAME="Teste", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="Teste",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def git(*args, cwd):
    return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=cwd, env=ENV, capture_output=True,
                          text=True, check=True).stdout.strip()


class Servidor(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        caminho = self.path
        base = f"repos/{V.ORG}/"
        if caminho.startswith("/api/"):
            api = caminho[5:]
            if api == f"{base}{V.REPO}/releases?per_page=100":
                return self.responder(json.dumps(estado["releases"]).encode())
            if api.endswith("/rules/branches/main"):
                regras = [{"type": "deletion"}, {"type": "non_fast_forward"}] if estado["protegida"] else []
                return self.responder(json.dumps(regras).encode())
            if api == f"{base}{V.REPO}/rulesets":
                return self.responder(json.dumps([{"id": 7, "name": "versões", "target": "tag",
                                                   "enforcement": estado["tags"]}]).encode())
            if api == f"{base}{V.REPO}/rulesets/7":
                return self.responder(json.dumps({"name": "versões", "enforcement": estado["tags"],
                                                  "conditions": {"ref_name": {"include": ["refs/tags/v*"]}},
                                                  "rules": [{"type": "deletion"}, {"type": "update"}]}).encode())
            if api == f"{base}{V.REPO_SITE}":
                return self.responder(json.dumps({"has_wiki": False, "has_issues": False, "has_projects": False}).encode())
            return self.responder(b"{}", 404)
        if caminho.startswith("/dl/"):  # como o GitHub: o download redireciona para o servidor de arquivos
            self.send_response(302)
            self.send_header("Location", "/cdn/" + caminho[4:])
            self.end_headers()
            return
        if caminho.startswith("/cdn/"):
            nome = caminho.split("/")[-1]
            return self.responder(estado["arquivos"][nome]) if nome in estado["arquivos"] else self.responder(b"", 404)
        if caminho.startswith("/site/"):
            n = caminho[6:]
            return self.responder(estado["site"][n]) if n in estado["site"] else self.responder(b"", 404)
        self.responder(b"", 404)

    def responder(self, corpo, status=200):
        self.send_response(status)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


def asset(nome, dados, base):
    return {"name": nome, "size": len(dados), "digest": "sha256:" + sha(dados),
            "browser_download_url": f"{base}/dl/{TAG}/{nome}"}


def rodar():
    v = V.Vigia()
    codigo = v.rodar()
    return codigo, v.itens


def com(itens, situacao, trecho):
    return [i for i in itens if i["situacao"] == situacao and trecho in (i["item"] + " " + i["detalhe"])]


def main():
    raiz = tempfile.mkdtemp(prefix="yakuza_vigia_")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        # programa, release e registro local
        prog = os.path.join(raiz, "prog")
        for rel, dados in (("ConfiguradorYakuza.exe", b"MZ"), ("motor/motor.py", b"print(1)"),
                           ("python/python.exe", b"py"), ("conteudo/conteudo.json", b"{}")):
            os.makedirs(os.path.dirname(os.path.join(prog, rel)), exist_ok=True)
            open(os.path.join(prog, rel), "wb").write(dados)
        pasta_rel = os.path.join(raiz, "release")
        m = AT.gerar(prog, TAG, "v1.2.0", SEMENTE, pasta_rel)
        arquivos = {n: open(os.path.join(pasta_rel, n), "rb").read() for n in [AT.MANIFESTO, AT.ASSINATURA, *m["partes"]]}
        exe, pck = b"instalador de teste", b"pacote interfaces"
        arquivos[f"Instalador-Yakuza-{TAG}.exe"] = exe
        arquivos["interfaces.pck"] = pck
        estado["arquivos"] = dict(arquivos)
        pub = os.path.join(raiz, "chave.pub")
        open(pub, "w").write(ED.chave_publica(SEMENTE).hex())
        dist = os.path.join(raiz, "dist")
        os.makedirs(os.path.join(dist, TAG))
        json.dump({"pacotes": {"interfaces.pck": {"tamanho": len(pck), "sha256": sha(pck)}}},
                  open(os.path.join(dist, TAG, "versao.json"), "w"))

        def release(tag=TAG, imutavel=True, extra=None):
            return {"tag_name": tag, "immutable": imutavel,
                    "assets": [asset(n, d, base) for n, d in arquivos.items()] + (extra or [])}
        estado["releases"] = [release()]

        # código: repositório "do GitHub" (bare) e o clone deste PC, com a tag anotada no commit da montagem
        cod_git, cod = os.path.join(raiz, "codigo.git"), os.path.join(raiz, "codigo")
        git("init", "-q", "--bare", "-b", "main", cod_git, cwd=raiz)
        git("clone", "-q", cod_git, cod, cwd=raiz)
        open(os.path.join(cod, "a.py"), "w").write("a = 1\n")
        git("add", "-A", cwd=cod)
        git("commit", "-q", "-m", "um", cwd=cod)
        git("branch", "-M", "main", cwd=cod)
        c1 = git("rev-parse", "HEAD", cwd=cod)
        git("tag", "-a", TAG, "-m", TAG, cwd=cod)
        git("push", "-q", "origin", "main", TAG, cwd=cod)
        revs = os.path.join(raiz, "revisoes")
        os.makedirs(revs)
        json.dump({"versao": TAG, "sha256": sha(exe), "commit": c1, "aprovado": True},
                  open(os.path.join(revs, f"{TAG}.json"), "w"))

        # site: clone com index.html, instalador.json e instalador.sig
        site_git, site = os.path.join(raiz, "site.git"), os.path.join(raiz, "site-github")
        git("init", "-q", "--bare", "-b", "main", site_git, cwd=raiz)
        git("clone", "-q", site_git, site, cwd=raiz)
        link_exe = f"{V.RELEASES}{TAG}/Instalador-Yakuza-{TAG}.exe"
        link_pck = f"{V.RELEASES}{TAG}/interfaces.pck"
        index = (f'<a href="#topo">topo</a><a href="{V.REPOSITORIO}">código</a><a href="{link_exe}">instalador</a>'
                 f'<a href="{link_pck}">pck</a><img src="img/a.webp">').encode()
        aviso = json.dumps({"formato": 1, "versao": TAG, "data": "2026-12-04", "novidades": ["x"]}).encode()
        conteudo_site = {"index.html": index, "instalador.json": aviso,
                         "instalador.sig": ED.assinar(SEMENTE, AT.PREFIXO_AVISO + aviso), "img/a.webp": b"webp",
                         ".nojekyll": b""}
        for n, d in conteudo_site.items():
            os.makedirs(os.path.dirname(os.path.join(site, n)) or site, exist_ok=True)
            open(os.path.join(site, n), "wb").write(d)
        git("add", "-A", cwd=site)
        git("commit", "-q", "-m", "site", cwd=site)
        git("branch", "-M", "main", cwd=site)
        git("push", "-q", "origin", "main", cwd=site)
        estado["site"] = {n: d for n, d in conteudo_site.items() if n != ".nojekyll"}
        conteudo = os.path.join(raiz, "conteudo.json")
        json.dump({"downloads": {"interfaces.pck": [{"servico": "GitHub", "url": link_pck, "sha256": sha(pck)}]},
                   "instalador": {"links": [{"servico": "GitHub", "url": link_exe, "sha256": sha(exe)}]}},
                  open(conteudo, "w"))

        V.API, V.SITE, V.URL_CODIGO, V.URL_SITE = base + "/api/", base + "/site/", cod_git, site_git
        V.RAIZ, V.SITE_GITHUB, V.REVISOES, V.DISTRIBUICAO, V.CONTEUDO = cod, site, revs, dist, conteudo
        V.SAIDA_VIGIA, V.CHAVE_PUBLICA = os.path.join(raiz, "vigia"), pub
        V.permitido = lambda u: u.startswith(base + "/")

        print("1) Tudo certo")
        codigo, itens = rodar()
        ok(codigo == 0 and not [i for i in itens if i["situacao"] in ("DIVERGE", "não conferido")],
           f"tudo igual: código 0 ({[i for i in itens if i['situacao'] != 'ok']})")
        ok(com(itens, "ok", "SHA-256 igual ao da revisão") and com(itens, "ok", "cada parte com o SHA-256 do manifesto")
           and com(itens, "ok", "interfaces.pck iguais ao registro") and com(itens, "ok", "release imutável")
           and com(itens, "ok", "no commit da montagem revisada") and com(itens, "ok", "4 arquivos iguais ao clone")
           and com(itens, "ok", "instalador.json assinado") and com(itens, "ok", "2 downloads das releases oficiais"),
           "cada parte conferida: .exe, manifesto e partes, avulsos, imutável, tag, site, aviso e links")
        V.gravar(V.Vigia())
        ok(os.path.isfile(os.path.join(raiz, "vigia", "ultimo.json")), "o último resultado fica gravado")

        print("2) Divergências")
        estado["releases"] = [dict(release(), assets=[dict(a, digest="sha256:" + "0" * 64)
                                                      if a["name"].endswith(".exe") else a for a in release()["assets"]])]
        codigo, itens = rodar()
        ok(codigo == 1 and com(itens, "DIVERGE", "SHA-256 diferente do aprovado")
           and com(itens, "DIVERGE", "SHA-256 diferente do registrado"),
           "digest do .exe diferente: DIVERGE na release e no link do site")
        estado["releases"] = [release(), release("v1.2.3")]
        codigo, itens = rodar()
        ok(codigo == 1 and com(itens, "DIVERGE", "release v1.2.3"), "release desconhecida (sem revisão): DIVERGE")
        estado["releases"] = [release(extra=[asset("extra.exe", b"x", base)])]
        codigo, itens = rodar()
        ok(codigo == 1 and com(itens, "DIVERGE", "arquivo a mais: extra.exe"), "arquivo a mais na release: DIVERGE")
        estado["releases"] = [release(imutavel=False)]
        codigo, itens = rodar()
        ok(codigo == 1 and com(itens, "DIVERGE", "não está imutável"), "release da v1.2.2 sem imutabilidade: DIVERGE")
        estado["releases"] = [release()]
        estado["arquivos"] = dict(arquivos, **{AT.ASSINATURA: ED.assinar(bytes(32), arquivos[AT.MANIFESTO])})
        codigo, itens = rodar()
        ok(codigo == 1 and com(itens, "DIVERGE", "assinatura do manifesto não confere"),
           "manifesto assinado por outra chave: DIVERGE")
        estado["arquivos"] = dict(arquivos)

        trocado = index.replace(link_exe.encode(), b"https://exemplo.invalid/Instalador.exe")
        estado["site"]["index.html"] = trocado
        codigo, itens = rodar()
        ok(codigo == 1 and com(itens, "DIVERGE", "diferentes do clone: index.html")
           and com(itens, "DIVERGE", "endereço externo desconhecido: https://exemplo.invalid"),
           "link trocado no site: DIVERGE nos arquivos e nos links no ar")
        estado["site"]["index.html"] = index
        estado["site"]["instalador.json"] = aviso.replace(TAG.encode(), b"v9.9.9")
        codigo, itens = rodar()
        ok(codigo == 1 and com(itens, "DIVERGE", "assinatura do instalador.json ausente ou inválida"),
           "aviso alterado no site: DIVERGE")
        estado["site"]["instalador.json"] = aviso
        del estado["site"]["img/a.webp"]
        codigo, itens = rodar()
        ok(codigo == 1 and com(itens, "DIVERGE", "fora do ar: img/a.webp"), "arquivo do site fora do ar: DIVERGE")
        estado["site"]["img/a.webp"] = b"webp"

        # tag movida para outro commit no "GitHub"
        outro = os.path.join(raiz, "outro")
        git("clone", "-q", cod_git, outro, cwd=raiz)
        open(os.path.join(outro, "b.py"), "w").write("b = 1\n")
        git("add", "-A", cwd=outro)
        git("commit", "-q", "-m", "de fora", cwd=outro)
        git("tag", "-f", "-a", TAG, "-m", TAG, cwd=outro)
        git("push", "-q", "-f", "origin", f"refs/tags/{TAG}", cwd=outro)
        codigo, itens = rodar()
        ok(codigo == 1 and com(itens, "DIVERGE", f"tag {TAG}"), "tag em outro commit: DIVERGE")
        git("push", "-q", "-f", "origin", f"refs/tags/{TAG}", cwd=cod)
        # commit no GitHub que não saiu deste clone
        git("push", "-q", "origin", "main", cwd=outro)
        codigo, itens = rodar()
        ok(codigo == 1 and com(itens, "DIVERGE", "não saiu deste clone"), "commit remoto desconhecido: DIVERGE")
        git("push", "-q", "-f", "origin", "main", cwd=cod)
        # clone à frente: envio pendente
        open(os.path.join(cod, "c.py"), "w").write("c = 1\n")
        git("add", "-A", cwd=cod)
        git("commit", "-q", "-m", "local", cwd=cod)
        codigo, itens = rodar()
        ok(codigo == 0 and com(itens, "lembrete", "envio pendente: o clone tem 1 commit"),
           f"clone à frente: lembrete de envio pendente, sem divergência ({[i for i in itens if i['situacao'] != 'ok']})")
        estado["protegida"] = False
        codigo, itens = rodar()
        ok(codigo == 0 and com(itens, "lembrete", "sem a regra ativa que impede apagar"), "main sem proteção: lembrete")
        estado["protegida"] = True
        estado["tags"] = "disabled"
        codigo, itens = rodar()
        ok(codigo == 0 and com(itens, "lembrete", "Enforcement status"), "regra das tags desligada: lembrete")
        estado["tags"] = "active"

        print("3) Sem rede")
        V.API, V.SITE = "http://127.0.0.1:9/api/", "http://127.0.0.1:9/site/"
        V.URL_CODIGO, V.URL_SITE = os.path.join(raiz, "nao_existe.git"), os.path.join(raiz, "nao_existe2.git")
        codigo, itens = rodar()
        ok(codigo == 2 and not com(itens, "DIVERGE", "") and com(itens, "não conferido", "lista de releases")
           and com(itens, "não conferido", "tags") and com(itens, "não conferido", "main (código)"),
           "sem rede: não conferido (código 2), nunca divergência")
    finally:
        srv.shutdown()
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
