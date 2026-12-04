"""Testes do aviso de versão nova e da atualização automática, com um servidor local e a compilação de teste do
Configurador.

    python testar_aviso.py

Precisa do pacote montado (montar.py). Nada é acessado na internet: o arquivo de versão, a assinatura dele e a release
(manifesto assinado com uma chave de teste e as partes) vêm do servidor local. Sem "sig" na resposta, o servidor assina o
corpo do arquivo de versão com a chave de teste (aviso legítimo); "sig": None responde 404 e "sig": bytes serve esses
bytes no lugar da assinatura.
"""
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
sys.path.insert(0, INST)
sys.path.insert(0, os.path.join(INST, "motor"))
import montar as MT  # noqa: E402
import atualizacao as AT  # noqa: E402
import ed25519 as ED  # noqa: E402

falhas = []
pedidos = []
resposta = {}
release = {"pasta": None, "redirecionar": False, "fora": False, "cair": None}
SEMENTE = bytes(range(7, 39))


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


class Servidor(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        pedidos.append((self.path, dict(self.headers), self.command))
        if self.path.startswith("/rel/") or self.path.startswith("/cdn/"):
            return self.servir_release()
        r = dict(resposta)
        if self.path == "/instalador.sig":
            r = self.assinatura(r)
        if self.path == "/outro":
            r = {"status": 200, "corpo": json.dumps({"formato": 1, "versao": "v9.9.9"}).encode()}
        if r.get("espera"):
            time.sleep(r["espera"])
        try:
            self.send_response(r.get("status", 200))
            for k, v in r.get("cabecalhos", {}).items():
                self.send_header(k, v)
            self.end_headers()
            corpo = r.get("corpo", b"")
            if r.get("gotas"):
                for i in range(0, len(corpo), 1):
                    self.wfile.write(corpo[i:i + 1])
                    self.wfile.flush()
                    time.sleep(0.2)
            else:
                self.wfile.write(corpo)
        except OSError:
            pass

    @staticmethod
    def assinatura(r):
        if "sig" not in r:
            return dict(r, status=200, cabecalhos={}, corpo=ED.assinar(SEMENTE, AT.PREFIXO_AVISO + r.get("corpo", b"")))
        if r["sig"] is None:
            return {"status": 404}
        return dict(r, status=200, cabecalhos={}, corpo=r["sig"])

    def servir_release(self):
        """/rel/<versão>/<nome>: como o GitHub, pode redirecionar para /cdn/ (o servidor de arquivos)."""
        try:
            nome = self.path.split("/")[-1]
            if self.path.startswith("/rel/") and release["fora"] and nome.startswith("parte-"):
                self.send_response(302)
                self.send_header("Location", "http://exemplo.invalid/" + nome)
                self.end_headers()
                return
            if self.path.startswith("/rel/") and release["redirecionar"]:
                self.send_response(302)
                self.send_header("Location", "/cdn/" + "/".join(self.path.split("/")[2:]))
                self.end_headers()
                return
            arq = os.path.join(release["pasta"] or "", self.path.split("/")[-2], nome)
            if not release["pasta"] or not os.path.isfile(arq):
                self.send_response(404)
                self.end_headers()
                return
            dados = open(arq, "rb").read()
            self.send_response(200)
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            if release["cair"] == nome:
                self.wfile.write(dados[:len(dados) // 2])
                self.wfile.flush()
                self.connection.shutdown(2)
                return
            self.wfile.write(dados)
        except OSError:
            pass

    def log_message(self, *a):
        pass


def anuncio(versao="v1.2.0", **k):
    return {"corpo": json.dumps(dict({"formato": 1, "versao": versao, "data": "2026-12-01", "novidades": ["Uma", "Duas"]}, **k),
                                ensure_ascii=False).encode("utf-8")}


def programa(app):
    """{caminho: bytes} das árvores do programa."""
    return {k: open(p, "rb").read() for k, p in AT.arquivos_do_programa(app).items()}


def nova_versao(app, destino, versao, exe_novo=False):
    """Cópia do programa com a versão trocada e alguns arquivos mudados; gera a release dela."""
    if os.path.isdir(destino):
        shutil.rmtree(destino)
    shutil.copytree(app, destino, ignore=shutil.ignore_patterns("_atualizacao", "*.old", "*.descartado", "jogos", "extensoes"))
    cj = os.path.join(destino, "conteudo", "conteudo.json")
    d = json.load(open(cj, encoding="utf-8"))
    d["versao"] = versao
    json.dump(d, open(cj, "w", encoding="utf-8"), ensure_ascii=False)
    with open(os.path.join(destino, "previa", f"nova_{versao}.txt"), "w") as f:
        f.write(versao)
    velhas = sorted(n for n in os.listdir(os.path.join(destino, "previa")) if n.startswith("nova_") and versao not in n)
    for n in velhas:
        os.remove(os.path.join(destino, "previa", n))
    if exe_novo:
        with open(os.path.join(destino, "ConfiguradorYakuza.exe"), "ab") as f:
            f.write(versao.encode() * 8)  # bytes a mais no fim: continua executável
    rel = os.path.join(destino + "_release", versao)
    AT.gerar(destino, versao, "v1.2.0", SEMENTE, rel)
    release["pasta"] = os.path.dirname(rel)
    return rel


def atualizacao(rodar, app, raiz):
    print("8) Atualização automática")
    estado = os.path.join(raiz, "estado")
    for n, dados in (("jogos/abc/estado.json", b"{}"), ("extensoes/e.yakext", b"ext")):  # estado na pasta do programa
        os.makedirs(os.path.dirname(os.path.join(app, n)), exist_ok=True)
        open(os.path.join(app, n), "wb").write(dados)
    with open(os.path.join(estado, "configurador.json"), "w") as f:
        f.write('{"atualizacao": "automatica"}')
    v2 = os.path.join(raiz, "v2")
    rel = nova_versao(app, v2, "v9.0.0")
    antes = programa(app)
    # parte adulterada: o motor recusa e nada muda
    zp = os.path.join(rel, "parte-conteudo.zip")
    bom = open(zp, "rb").read()
    open(zp, "wb").write(bom[:-10] + b"x" * 10)
    d = rodar("--atualizar", "v9.0.0", "@")
    ok(not d["ok"] and programa(app) == antes and not d["pendente"], f"parte adulterada: recusa e nada muda ({d['mensagem']})")
    ok(d["codigo"] == "conferencia", "parte adulterada: código conferencia")
    resposta.clear()
    resposta.update(anuncio("v9.0.0"))
    t = rodar("--relatorio", "@")
    ok(t["aviso"] and t["codigo_atualizacao"] == "conferencia" and "conferência" in t["titulo"] and not t["botao_pagina"]
       and any("outro caminho" in n for n in t["novidades"]) and not any("página" in n for n in t["novidades"]),
       f"parte adulterada na tela: não passou na conferência, sem o botão da página ({t['titulo']})")
    open(zp, "wb").write(bom)
    # queda no meio do download
    release["cair"] = "parte-conteudo.zip"
    d = rodar("--atualizar", "v9.0.0", "@")
    release["cair"] = None
    ok(not d["ok"] and programa(app) == antes and not d["pendente"], f"queda no meio do download: nada muda ({d['mensagem']})")
    ok(d["codigo"] != "conferencia", "queda no meio do download: não é falha de conferência")
    release["cair"] = "parte-conteudo.zip"
    t = rodar("--relatorio", "@")
    release["cair"] = None
    ok(t["estado_atualizacao"] == "falhou" and t["codigo_atualizacao"] != "conferencia" and t["botao_pagina"],
       "queda no meio do download na tela: mensagem de sempre, com o botão da página")
    # redirecionamento para fora da lista
    release["fora"] = True
    d = rodar("--atualizar", "v9.0.0", "@")
    release["fora"] = False
    ok(not d["ok"] and "fora do GitHub" in (d["mensagem"] or "") and programa(app) == antes
       and not [x for x in pedidos if "exemplo.invalid" in x[0]], "domínio fora da lista: abandona sem acessar")
    # preparar só (troca pendente) e falhar no meio da troca: volta tudo
    d = rodar("--atualizar", "v9.0.0", "@", YAKUZA_SO_PREPARAR="1")
    ok(d["ok"] and d["pendente"] == "v9.0.0" and programa(app) == antes, "preparada: os arquivos só mudam na próxima abertura")
    # troca preparada com caminho fora da pasta do programa (pendente.json alterado): nada é tocado
    arq_pend = os.path.join(app, "_atualizacao", "pendente.json")
    original = open(arq_pend, "rb").read()
    pend = json.loads(original)
    fora = os.path.join(raiz, "fora_do_programa.txt")
    for nome, muda in (("caminho com ..", {"trocar": pend["trocar"] + ["../fora_do_programa.txt"]}),
                       ("caminho absoluto", {"remover": [fora.replace("\\", "/")]}),
                       ("preparo fora da pasta", {"preparo": raiz})):
        open(fora, "wb").write(b"fica")
        rodar("--atualizar", "v9.0.0", "@", YAKUZA_SO_PREPARAR="1")  # a recusa anterior apaga o preparo: prepara de novo
        pend = json.load(open(arq_pend, encoding="utf-8"))
        json.dump(dict(pend, **muda), open(arq_pend, "w", encoding="utf-8"))
        d = rodar("--atualizar", "v9.0.0", "@", YAKUZA_SO_APLICAR="1")
        ok(d["aplicada"] is False and programa(app) == antes and open(fora, "rb").read() == b"fica"
           and "fora da pasta do programa" in (d.get("mensagem_troca") or ""),
           f"pendente.json com {nome}: a troca é recusada e nada muda")
    rodar("--atualizar", "v9.0.0", "@", YAKUZA_SO_PREPARAR="1")  # volta à troca preparada, sem alteração
    trava = open(os.path.join(app, "conteudo", "conteudo.json"), "rb")  # aberto: o Windows não deixa mover
    try:
        d = rodar("--atualizar", "v9.0.0", "@")
    finally:
        trava.close()
    ok(d["ok"] and d["aplicada"] is False and programa(app) == antes and not os.path.exists(os.path.join(app, "_atualizacao", "journal.json")),
       f"falha no meio da troca: todos os arquivos voltam ({d['mensagem_troca']})")
    # atualização só de conteúdo, pelo redirecionamento do GitHub
    release["redirecionar"] = True
    d = rodar("--atualizar", "v9.0.0", "@")
    release["redirecionar"] = False
    partes = sorted({x[0].split("/")[-1] for x in pedidos if "/parte-" in x[0]})
    ok(d["ok"] and d["aplicada"] and not d["exe"], f"só conteúdo: atualizada sem trocar o .exe ({d['mensagem']}{d['mensagem_troca']})")
    ok(programa(app) == programa(v2), "programa atualizado = instalação nova da mesma versão, arquivo por arquivo")
    ok("parte-python.zip" not in partes and "parte-programa.zip" not in partes and partes,
       f"baixou só as partes que mudaram: {partes}")
    ok(open(os.path.join(app, "jogos", "abc", "estado.json"), "rb").read() == b"{}"
       and os.path.isfile(os.path.join(app, "extensoes", "e.yakext"))
       and json.load(open(os.path.join(estado, "configurador.json")))["atualizacao"] == "automatica",
       "estado do jogo, extensões e escolhas mantidos")
    # com troca do .exe
    v3 = os.path.join(raiz, "v3")
    nova_versao(app, v3, "v9.1.0", exe_novo=True)
    # um .old de uma troca anterior que não pôde ser apagado (antivírus segurando): a troca nem começa,
    # em vez de o Reverter tomar o .old antigo pelo .exe trocado
    antes = programa(app)
    velho = os.path.join(app, "ConfiguradorYakuza.exe.old")
    open(velho, "wb").write(b"sobra antiga")
    trava = open(velho, "rb")  # aberto pelo Python: o Windows não deixa apagar
    try:
        d = rodar("--atualizar", "v9.1.0", "@")
    finally:
        trava.close()
    ok(not d["aplicada"] and programa(app) == antes and not os.path.exists(os.path.join(app, "_atualizacao", "journal.json")),
       f".old antigo preso: a troca não começa e nada muda ({d.get('mensagem_troca')})")
    os.remove(velho)
    d = rodar("--atualizar", "v9.1.0", "@")
    ok(d["ok"] and d["aplicada"] and d["exe"] and programa(app) == programa(v3)
       and os.path.isfile(os.path.join(app, "ConfiguradorYakuza.exe.old")), "com o .exe: trocado em uso (o antigo vira .old)")
    d = rodar("--atualizar", "v9.1.0", "@")
    ok(not os.path.exists(os.path.join(app, "ConfiguradorYakuza.exe.old")) and not d["ok"],
       "na abertura seguinte as sobras somem, e a mesma versão não é baixada de novo")
    # troca interrompida (energia caiu): o journal ficou "trocando"; a abertura seguinte desfaz
    v4 = os.path.join(raiz, "v4")
    nova_versao(app, v4, "v9.2.0")
    d = rodar("--atualizar", "v9.2.0", "@", YAKUZA_SO_PREPARAR="1")
    antes = programa(app)
    pend = json.load(open(os.path.join(app, "_atualizacao", "pendente.json"), encoding="utf-8"))
    rel_a = pend["trocar"][0]
    atual = os.path.join(app, *rel_a.split("/"))
    guard = os.path.join(app, "_atualizacao", "anterior", *rel_a.split("/"))
    os.makedirs(os.path.dirname(guard), exist_ok=True)
    itens = [{"rel": r, "novo": True, "tinha": os.path.isfile(os.path.join(app, *r.split("/")))} for r in pend["trocar"]]
    os.replace(atual, guard)
    os.replace(os.path.join(pend["preparo"], *rel_a.split("/")), atual)
    json.dump({"estado": "trocando", "versao": "v9.2.0", "preparo": pend["preparo"], "itens": itens},
              open(os.path.join(app, "_atualizacao", "journal.json"), "w", encoding="utf-8"))
    os.remove(os.path.join(app, "_atualizacao", "pendente.json"))
    d = rodar("--atualizar", "v9.1.0", "@")
    ok(d["recuperado"] and "interrompida" in d["recuperado"] and programa(app) == antes,
       "troca interrompida: na abertura seguinte volta à versão anterior, arquivo por arquivo")


def main():
    versao = json.load(open(os.path.join(MT.PACOTE, "conteudo", "conteudo.json"), encoding="utf-8"))["versao"]
    raiz = tempfile.mkdtemp(prefix="yakuza_aviso_")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/instalador.json"
    try:
        saida_teste = MT.compilar_configurador(versao, teste=True)
        app = os.path.join(raiz, "app")
        os.makedirs(app)
        for d in ("python", "previa"):
            shutil.copytree(os.path.join(MT.PACOTE, d), os.path.join(app, d))
        MT.copiar_motor(os.path.join(app, "motor"))
        with open(os.path.join(app, "motor", "chave_atualizacoes.pub"), "w", encoding="ascii") as f:
            f.write(ED.chave_publica(SEMENTE).hex() + "  # chave de teste\n")
        os.makedirs(os.path.join(app, "conteudo"))
        for d in ("bestas", "gfx"):
            shutil.copytree(os.path.join(MT.PACOTE, "conteudo", d), os.path.join(app, "conteudo", d))
        shutil.copy(os.path.join(MT.PACOTE, "conteudo", "conteudo.json"), os.path.join(app, "conteudo"))
        exe = shutil.copy(os.path.join(saida_teste, "ConfiguradorYakuza.exe"), app)
        shutil.copy(os.path.join(saida_teste, "ConfiguradorYakuza.exe.config"), app)
        url_rel = f"http://127.0.0.1:{srv.server_address[1]}/rel/"
        env = dict(os.environ, YAKUZA_SITE_TESTE=url, YAKUZA_ESTADO=os.path.join(raiz, "estado"), YAKUZA_RELEASE_TESTE=url_rel)

        def rodar(*args, endereco=url, **amb):
            arq = os.path.join(raiz, "r.json")
            if os.path.exists(arq):
                os.remove(arq)
            pedidos.clear()
            subprocess.run([exe, *[arq if a == "@" else a for a in args]], env=dict(env, YAKUZA_SITE_TESTE=endereco, **amb),
                           timeout=180)
            return json.load(open(arq, encoding="utf-8"))

        def consultas():
            return [x for x in pedidos if x[0] == "/instalador.json"]

        def consulta(r, atual="v1.1.0", **k):
            resposta.clear()
            resposta.update(r)
            return rodar("--consulta", atual, "@", **k)

        print("1) Comparação")
        for site, atual, espera in (("v1.2.0", "v1.1.0", True), ("v1.1.0", "v1.1.0", False), ("v1.0.9", "v1.1.0", False),
                                    ("v1.10.0", "v1.9.0", True), ("v2.0.0", "v1.99.99", True),
                                    ("v1.2.0-beta", "v1.1.0", True), ("v1.2.0-beta", "v1.2.0", False),
                                    ("v1.2.0", "v1.2.0-beta3", True), ("v1.2.0-beta2", "v1.2.0-beta", True),
                                    ("v1.2.0-beta10", "v1.2.0-beta9", True), ("v1.2.0-beta", "v1.2.0-beta2", False)):
            d = consulta(anuncio(site), atual)
            ok((d["versao"] == site) == espera, f"site {site}, programa {atual}: {'avisa' if espera else 'não avisa'}")
        print("2) Pedido")
        consulta(anuncio())
        h = {k.lower(): v for k, v in pedidos[0][1].items()}
        ok(sorted(x[0] for x in pedidos) == ["/instalador.json", "/instalador.sig"] and all(x[2] == "GET" for x in pedidos),
           "um GET do arquivo de versão e um da assinatura, sem parâmetros")
        hs = [{k.lower(): v for k, v in x[1].items()} for x in pedidos]
        ok(all(set(h) <= {"host", "user-agent", "accept", "connection", "cache-control", "pragma"}
               and h["user-agent"] == "ConfiguradorYakuza" for h in hs), f"sem cookies nem dados do jogador: {sorted(h)}")
        print("3) Respostas ruins são ignoradas em silêncio")
        for nome, r in (("404", {"status": 404, "corpo": anuncio()["corpo"]}), ("500", {"status": 500}),
                        ("vazio", {"corpo": b""}), ("não é JSON", {"corpo": b"<html>oi</html>"}),
                        ("JSON de outro tipo", {"corpo": b"[1,2]"}), ("UTF-8 inválido", {"corpo": b'{"formato":1,"versao":"v9.0.0","x":"\xff"}'}),
                        ("formato 2", anuncio(formato=2)), ("formato em texto", anuncio(formato="1")),
                        ("versão fora do formato", anuncio("9.9.9")), ("versão com comando", anuncio("v9.9.9; calc.exe")),
                        ("versão com quebra de linha", anuncio("v9.9.9\n")), ("versão numérica", anuncio(9)),
                        ("número enorme", anuncio("v99999999999.0.0")),
                        ("grande demais", anuncio(novidades=["x" * 70000])),
                        ("grande sem tamanho declarado", {"corpo": b" " * 70000 + anuncio()["corpo"]}),
                        ("redirecionamento", {"status": 302, "cabecalhos": {"Location": "/outro"}}),
                        ("aninhado demais", {"corpo": b'{"formato":1,"versao":"v9.0.0","a":' + b"[" * 500 + b"]" * 500 + b"}"})):
            d = consulta(r)
            ok(d["versao"] is None, nome)
            if nome == "redirecionamento":
                ok(not [x for x in pedidos if x[0] == "/outro"], "redirecionamento não é seguido")
        print("4) Demora e falta de rede")
        d = consulta(dict(anuncio(), espera=9))
        ok(d["versao"] is None and d["ms"] < 7000, f"servidor lento: desiste em {d['ms']} ms")
        d = consulta(dict(anuncio(), gotas=True))
        ok(d["versao"] is None and d["ms"] < 7000, f"resposta em gotas: desiste em {d['ms']} ms")
        d = consulta(anuncio(), endereco="http://127.0.0.1:9/")
        ok(d["versao"] is None, "sem servidor")
        d = consulta(anuncio(), endereco="http://endereco-que-nao-existe.invalid/")
        ok(d["versao"] is None and d["ms"] < 7000, "endereço que não existe")
        print("5) Texto")
        d = consulta(anuncio(novidades=["a" * 300, "b\u0007\nc", "<b>x</b>", "", "4", "5", "6", "7"], link="https://ruim.example",
                             url="file:///c:/windows", comando="calc.exe"))
        ok(len(d["novidades"]) <= 5 and len(d["novidades"][0]) <= 121 and d["novidades"][1] == "bc", "novidades limitadas e sem controle")
        ok("<b>x</b>" in d["novidades"], "marcação fica como texto puro")
        ok("ruim" not in json.dumps(d), "endereços do arquivo não são usados")
        d = consulta(anuncio(novidades="texto solto"))
        ok(d["versao"] == "v1.2.0" and d["novidades"] == [], "novidades de outro tipo são descartadas")
        print("5b) Extensões revogadas (revisão de segurança v1.2.0, M1)")
        rev = os.path.join(raiz, "estado", "extensoes", "revogadas_assinadas.json")
        antigo = os.path.join(raiz, "estado", "extensoes", "revogadas.json")  # das versões até a v1.2.1: não é lido
        os.makedirs(os.path.dirname(antigo), exist_ok=True)
        with open(antigo, "w", encoding="utf-8") as f:
            json.dump(["e" * 64], f)
        h1, h2, h3 = "a" * 64, "b" * 64, "c" * 64
        consulta(anuncio("v1.1.0", extensoes_revogadas=[h1, "NAO-HEX", "A" * 64, 7, h1]))
        ok(json.load(open(rev, encoding="utf-8")) == [h1], "sem versão nova a revogação vale; inválidos e repetidos são ignorados")
        ok("e" * 64 not in open(rev, encoding="utf-8").read(), "a lista antiga (revogadas.json, sem assinatura) não é levada")
        consulta(anuncio(extensoes_revogadas=[h2]))
        ok(json.load(open(rev, encoding="utf-8")) == [h1, h2], "a lista só cresce")
        consulta(anuncio())
        consulta(anuncio(), endereco="http://127.0.0.1:9/")
        ok(json.load(open(rev, encoding="utf-8")) == [h1, h2], "site sem a lista ou sem internet: continua revogada")
        consulta(anuncio(extensoes_revogadas=h3))
        ok(h3 not in open(rev, encoding="utf-8").read(), "campo de outro tipo é ignorado")
        consulta(anuncio(extensoes_revogadas=["d" * 64] * 3 + [f"{i:064x}" for i in range(100)]))
        guardadas = json.load(open(rev, encoding="utf-8"))
        ok(len(guardadas) <= 2 + 64, f"no máximo 64 por consulta ({len(guardadas) - 2} acrescentados)")
        print("5c) Assinatura do aviso")
        d = consulta(anuncio())
        ok(d["versao"] == "v1.2.0" and d["novidades"] == ["Uma", "Duas"], "assinatura válida: avisa com as novidades")
        forjado = anuncio(novidades=["Baixe a versão nova em outro lugar"])
        for nome, sig in (("sem assinatura (404)", None), ("assinatura vazia", b""),
                          ("assinatura de manifesto (sem o prefixo do aviso)", ED.assinar(SEMENTE, forjado["corpo"])),
                          ("assinada por outra chave", ED.assinar(bytes(32), AT.PREFIXO_AVISO + forjado["corpo"])),
                          ("assinatura de outro arquivo", ED.assinar(SEMENTE, AT.PREFIXO_AVISO + anuncio()["corpo"])),
                          ("assinatura com 63 bytes", ED.assinar(SEMENTE, AT.PREFIXO_AVISO + forjado["corpo"])[:63]),
                          ("assinatura com 65 bytes", ED.assinar(SEMENTE, AT.PREFIXO_AVISO + forjado["corpo"]) + b"x")):
            d = consulta(dict(forjado, sig=sig))
            ok(d["versao"] is None and not d["novidades"], f"{nome}: nenhum aviso")
        h4 = "e" * 64
        consulta(dict(anuncio("v1.1.0", extensoes_revogadas=[h4]), sig=None))
        ok(h4 not in (open(rev, encoding="utf-8").read() if os.path.exists(rev) else ""),
           "revogação sem assinatura não é guardada")
        consulta(anuncio("v1.1.0", extensoes_revogadas=[h4]))
        ok(h4 in open(rev, encoding="utf-8").read(), "revogação assinada é guardada")
        print("6) Tela e preferência")
        resposta.clear()
        resposta.update(anuncio("v9.9.9"))
        d = rodar("--relatorio", "@")
        ok(d["aviso"] and "v9.9.9" in d["titulo"] and d["avisar"] and len(consultas()) == 1, "ligada por padrão: avisa ao abrir")
        ok(d["modo"] == "automatica" and d["auto_habilitado"], "primeira abertura: atualização automática")
        ok(d["pagina"] == "https://interface-yakuza.github.io/#download", "o botão só conhece a página fixa")
        d = rodar("--relatorio", "@", "--caixa", "nao")
        ok(not d["aviso"] and not d["avisar"] and d["modo"] == "nao_verificar", "\"não verificar\" esconde o aviso na hora")
        d = rodar("--relatorio", "@")
        ok(not d["aviso"] and not d["avisar"] and not pedidos, "desligada e reaberta: nenhum pedido")
        for n in ("conteudo", "motor", "python", "previa"):  # o que o instalador troca ao instalar por cima
            ok(os.path.isdir(os.path.join(app, n)), f"pasta {n} presente") if n == "conteudo" else None
        ok(os.path.isfile(os.path.join(raiz, "estado", "configurador.json")), "a escolha fica fora das pastas trocadas pelo instalador")
        d = rodar("--relatorio", "@", "--caixa", "sim")
        ok(d["aviso"] and d["avisar"] and d["modo"] == "avisar" and not [x for x in pedidos if x[0].startswith("/rel/")],
           "\"só avisar\": consulta na hora e não baixa nada")
        d = rodar("--relatorio", "@", endereco="http://127.0.0.1:9/")
        ok(d["aberta"] and not d["aviso"], "sem internet o programa abre normalmente")
        with open(os.path.join(raiz, "estado", "configurador.json"), "w") as f:
            f.write("{quebrado")
        d = rodar("--relatorio", "@")
        ok(d["aberta"] and d["avisar"] and d["modo"] == "automatica", "preferência corrompida volta ao padrão")
        with open(os.path.join(raiz, "estado", "configurador.json"), "w") as f:
            f.write('{"avisar_versao": false}')
        d = rodar("--relatorio", "@")
        ok(d["modo"] == "nao_verificar" and not pedidos, "quem desligou a caixa no programa anterior fica em \"não verificar\"")
        with open(os.path.join(raiz, "estado", "configurador.json"), "w") as f:
            f.write('{"atualizacao": "automatica"}')
        resposta.clear()
        resposta.update(anuncio("v9.9.9", atualizacao_automatica=False))
        d = rodar("--relatorio", "@")
        ok(d["aviso"] and not d["auto_habilitado"] and not [x for x in pedidos if x[0].startswith("/rel/")],
           "nível 2 desligado no arquivo de versão: só avisa, não baixa nada, e a opção fica indisponível")
        resposta.clear()
        resposta.update(dict(anuncio("v9.9.9", atualizacao_automatica=False), sig=None))
        d = rodar("--relatorio", "@")
        ok(not d["aviso"] and not [x for x in pedidos if x[0].startswith("/rel/")],
           "desligar sem assinatura: nenhum aviso e nada baixado")
        resposta.clear()
        resposta.update(dict(anuncio("v9.9.9"), sig=None))
        d = rodar("--relatorio", "@")
        ok(not d["aviso"] and not d["botao_pagina"] and not [x for x in pedidos if x[0].startswith("/rel/")],
           "aviso sem assinatura: nada na tela, nenhum botão para a página e nada baixado")
        resposta.clear()
        resposta.update(anuncio("v9.9.9", atualizacao_automatica="nao"))
        d = rodar("--relatorio", "@")
        ok(d["auto_habilitado"], "campo com outro valor é ignorado")
        atualizacao(rodar, app, raiz)
        print("7) Compilação do jogador")
        b = open(os.path.join(MT.compilar_configurador(versao), "ConfiguradorYakuza.exe"), "rb").read()  # código atual
        ok(b"YAKUZA_SITE_TESTE" not in b and "YAKUZA_SITE_TESTE".encode("utf-16-le") not in b
           and "--relatorio".encode("utf-16-le") not in b, "sem endereço trocável nem modos de teste")
        ok("https://interface-yakuza.github.io/instalador.json".encode("utf-16-le") in b
           and "https://interface-yakuza.github.io/instalador.sig".encode("utf-16-le") in b,
           "endereços fixos em HTTPS (GitHub Pages): arquivo de versão e assinatura")
        ok("https://github.com/interface-yakuza/interface-yakuza/releases/download/".encode("utf-16-le") in b
           and "YAKUZA_RELEASE_TESTE".encode("utf-16-le") not in b and "--atualizar".encode("utf-16-le") not in b,
           "release fixa no GitHub, sem endereço trocável")
    finally:
        srv.shutdown()
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
