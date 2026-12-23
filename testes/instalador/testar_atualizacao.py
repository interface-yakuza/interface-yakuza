"""Testes dos pacotes de atualização (motor\\atualizacao.py) e da conferência de publicação deles.

    python testar_atualizacao.py

Tudo numa pasta temporária, com chaves de teste e uma árvore de programa pequena. Nada é acessado na internet.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
import _base  # noqa: E402,F401
import atualizacao as AT  # noqa: E402
import ed25519 as ED  # noqa: E402
import publicar as PB  # noqa: E402
import montar as MT  # noqa: E402

falhas = []
SEMENTE = bytes(range(32))
OUTRA = bytes(range(1, 33))
PUB = ED.chave_publica(SEMENTE)


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def recusa(f):
    try:
        f()
        return None
    except AT.ErroMotor as ex:
        return ex.mensagem


def codigo(f):
    try:
        f()
        return None
    except AT.ErroMotor as ex:
        return ex.codigo


def gravar(p, dados):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(dados)


def programa(raiz, versao, grande=b"G" * 1000, motor=b"print(1)"):
    """Árvore do programa + estado do jogador na mesma pasta (como em %LOCALAPPDATA%\\YakuzaInterface)."""
    gravar(os.path.join(raiz, "ConfiguradorYakuza.exe"), b"MZ" + versao.encode())
    gravar(os.path.join(raiz, "ConfiguradorYakuza.exe.config"), b"<config/>")
    gravar(os.path.join(raiz, "motor", "motor.py"), motor)
    gravar(os.path.join(raiz, "motor", "__pycache__", "x.pyc"), b"cache")
    gravar(os.path.join(raiz, "python", "python.exe"), b"py")
    gravar(os.path.join(raiz, "conteudo", "conteudo.json"), json.dumps({"versao": versao}).encode())
    gravar(os.path.join(raiz, "conteudo", "tema", "surfaces.pck.dados"), grande)
    gravar(os.path.join(raiz, "conteudo", "visual", "a.dds"), b"dds")
    gravar(os.path.join(raiz, "previa", "p.png"), b"png")
    # estado do jogador: nunca entra nem sai
    gravar(os.path.join(raiz, "jogos", "abc", "estado.json"), b"{}")
    gravar(os.path.join(raiz, "extensoes", "e.yakext"), b"ext")
    gravar(os.path.join(raiz, "configurador.json"), b'{"atualizacao":"automatica"}')


def aviso_teste(raiz, inst, pub):
    def assinar_aviso(b, semente=SEMENTE):
        return ED.assinar(semente, AT.PREFIXO_AVISO + b)

    def conf(b, s, versao="v1.2.0"):
        return AT.conferir_aviso(b, s, versao, pub)

    def cod(b, s, versao="v1.2.0"):
        return codigo(lambda: conf(b, s, versao))

    rev = ["a" * 64, "B" * 64, "c" * 63, 7, "d" * 64]
    linhas = ["Linha boa", "com\x07controle\x1b[31m", "x" * 200, "", "quarta", "quinta", "sexta"]
    d = {"formato": 1, "versao": "v1.3.0", "data": "2026-12-03", "novidades": linhas, "extensoes_revogadas": rev}
    b = json.dumps(d, ensure_ascii=False).encode("utf-8")
    r = conf(b, assinar_aviso(b))
    ok(r["versao"] == "v1.3.0" and r["automatica"], "aviso assinado: versão nova devolvida, atualização automática ligada")
    ok(r["novidades"][0] == "Linha boa" and r["novidades"][1] == "comcontrole[31m"
       and r["novidades"][2] == "x" * 120 + "…" and len(r["novidades"]) == 4,
       "novidades: sem caracteres de controle, linhas cortadas, vazias fora e no máximo 5 consideradas")
    ok(r["revogadas"] == ["a" * 64, "d" * 64], "revogadas: só identificadores no formato")
    ok(conf(b, assinar_aviso(b), "v1.3.0")["versao"] is None and conf(b, assinar_aviso(b), "v1.3.0")["novidades"] == []
       and conf(b, assinar_aviso(b), "v1.4.0")["revogadas"] == ["a" * 64, "d" * 64],
       "versão igual ou menor que a instalada: sem aviso nem novidades, revogadas valem")
    ok(cod(b, b"") == "aviso_invalido", "aviso sem assinatura: recusado")
    ok(cod(b, ED.assinar(SEMENTE, b)) == "aviso_invalido", "assinatura de manifesto (sem o prefixo) não vale para o aviso")
    ok(cod(b, assinar_aviso(b, OUTRA)) == "aviso_invalido", "aviso assinado por outra chave: recusado")
    ok(cod(b.replace(b"v1.3.0", b"v1.9.0"), assinar_aviso(b)) == "aviso_invalido", "aviso alterado depois de assinado: recusado")
    grande = json.dumps(dict(d, enchimento="x" * AT.LIMITE_AVISO)).encode()
    ok(cod(grande, assinar_aviso(grande)) == "aviso_invalido", "aviso acima do limite de tamanho: recusado")
    for nome, bb in (("JSON inválido", b"{nao"), ("formato desconhecido", json.dumps(dict(d, formato=2)).encode()),
                     ("formato como texto", json.dumps(dict(d, formato="1")).encode()), ("lista", b"[1]"),
                     ("aninhado demais", b'{"formato":1,"versao":"v9.0.0","a":' + b"[" * 500 + b"]" * 500 + b"}"),
                     ("aninhado além do limite", b'{"formato":1,"versao":"v9.0.0","a":[[[[1]]]]}')):
        ok(cod(bb, assinar_aviso(bb)) == "aviso_invalido", f"aviso assinado com {nome}: recusado")
    desl = json.dumps(dict(d, atualizacao_automatica=False)).encode()
    ok(conf(desl, assinar_aviso(desl))["automatica"] is False, "aviso assinado que desliga a atualização automática")
    textos = json.dumps(dict(d, a=[["[[[[", '\\"{{{']])).encode()
    ok(conf(textos, assinar_aviso(textos))["versao"] == "v1.3.0", "colchetes e aspas escapadas dentro de textos não contam")
    bom = b"\xef\xbb\xbf" + b
    ok(conf(bom, assinar_aviso(bom))["versao"] == "v1.3.0", "aviso com BOM: aceito")
    estranho = json.dumps(dict(d, versao="v1.3", novidades="texto")).encode()
    r = conf(estranho, assinar_aviso(estranho))
    ok(r["versao"] is None and r["novidades"] == [], "versão fora do formato: sem aviso")

    pasta = os.path.join(raiz, "aviso")
    os.makedirs(pasta)
    gravar(os.path.join(pasta, AT.AVISO), b)
    gravar(os.path.join(pasta, AT.ASSINATURA_AVISO), assinar_aviso(b))
    cmd = [sys.executable, os.path.join(inst, "motor", "motor.py"), "conferir-aviso", "--conteudo",
           os.path.join(inst, "conteudo"), "--aviso", os.path.join(pasta, AT.AVISO),
           "--assinatura", os.path.join(pasta, AT.ASSINATURA_AVISO)]
    res = json.loads(subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8").stdout.strip().splitlines()[-1])
    ok(res["ok"] and res["versao"] == "v1.3.0" and res["novidades"][0] == "Linha boa",
       "conferir-aviso pela linha de comando (versão comparada com a do conteúdo instalado)")
    gravar(os.path.join(pasta, AT.ASSINATURA_AVISO), ED.assinar(SEMENTE, b))
    res = json.loads(subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8").stdout.strip().splitlines()[-1])
    ok(not res["ok"] and res["codigo"] == "aviso_invalido", "conferir-aviso com a assinatura do manifesto: recusado")


def main():
    raiz = tempfile.mkdtemp(prefix="yakuza_atualizacao_")
    try:
        print("1) Montagem dos pacotes")
        v1, v2 = os.path.join(raiz, "v1"), os.path.join(raiz, "v2")
        programa(v1, "v1.2.0")
        programa(v2, "v1.3.0", grande=b"H" * 1000)
        os.remove(os.path.join(v2, "previa", "p.png"))
        gravar(os.path.join(v2, "previa", "q.png"), b"png2")
        rel = os.path.join(raiz, "release")
        m = AT.gerar(v2, "v1.3.0", "v1.2.0", SEMENTE, rel)
        bruto = open(os.path.join(rel, AT.MANIFESTO), "rb").read()
        sig = open(os.path.join(rel, AT.ASSINATURA), "rb").read()
        ok(ED.verificar(PUB, bruto, sig), "manifesto assinado com a chave dada")
        ok(set(m["arquivos"]) == {"ConfiguradorYakuza.exe", "ConfiguradorYakuza.exe.config", "motor/motor.py",
                                   "python/python.exe", "conteudo/conteudo.json", "conteudo/tema/surfaces.pck.dados",
                                   "conteudo/visual/a.dds", "previa/q.png"},
           "só as árvores do programa entram (sem estado, extensões, preferências nem __pycache__)")
        ok(m["arquivos"]["conteudo/tema/surfaces.pck.dados"]["parte"] == "parte-texturas.zip"
           and m["arquivos"]["ConfiguradorYakuza.exe"]["parte"] == "parte-programa.zip"
           and m["arquivos"]["motor/motor.py"]["parte"] == "parte-programa.zip"
           and m["arquivos"]["python/python.exe"]["parte"] == "parte-python.zip"
           and m["arquivos"]["conteudo/visual/a.dds"]["parte"] == "parte-conteudo.zip"
           and m["arquivos"]["previa/q.png"]["parte"] == "parte-conteudo.zip"
           and set(m["partes"]) == {"parte-programa.zip", "parte-python.zip", "parte-conteudo.zip", "parte-texturas.zip"},
           "partes por grupo; arquivo grande numa parte só dele")
        rel2 = os.path.join(raiz, "release2")
        AT.gerar(v2, "v1.3.0", "v1.2.0", SEMENTE, rel2)
        ok(all(open(os.path.join(rel, p), "rb").read() == open(os.path.join(rel2, p), "rb").read()
               for p in m["partes"] if os.path.isfile(os.path.join(rel2, p))),
           "a mesma árvore gera as mesmas partes, byte a byte")

        print("2) Conferência")
        r = AT.conferir(bruto, sig, "v1.2.0", "v1.3.0", v1, PUB)
        ok(set(r["partes"]) == {"parte-programa.zip", "parte-texturas.zip", "parte-conteudo.zip"}
           and r["remover"] == ["previa/p.png"] and r["exe"],
           "baixa só as partes com arquivos diferentes; lista o que saiu; avisa que o .exe muda")
        ok("assinatura" in (recusa(lambda: AT.conferir(bruto.replace(b"v1.3.0", b"v1.3.1", 1), sig, "v1.2.0", "v1.3.0",
                                                         v1, PUB)) or ""), "manifesto alterado é recusado")
        ok(recusa(lambda: AT.conferir(bruto, ED.assinar(OUTRA, bruto), "v1.2.0", "v1.3.0", v1, PUB)) is not None,
           "assinado por outra chave é recusado")
        ok(codigo(lambda: AT.conferir(bruto.replace(b"v1.3.0", b"v1.3.1", 1), sig, "v1.2.0", "v1.3.0", v1, PUB))
           == codigo(lambda: AT.conferir(bruto, ED.assinar(OUTRA, bruto), "v1.2.0", "v1.3.0", v1, PUB)) == "conferencia",
           "assinatura que não confere: código conferencia (a tela não manda baixar de fora)")
        ok(codigo(lambda: AT.conferir(bruto, sig, "v1.2.0", "v1.3.1", v1, PUB)) == "atualizacao_recusada",
           "manifesto válido de outra versão: código de recusa comum")
        ok(recusa(lambda: AT.conferir(bruto, sig, "v1.2.0", "v1.3.0", v1, ED.chave_publica(OUTRA))) is not None,
           "a chave das extensões (outra chave pública) não serve")
        ok(recusa(lambda: AT.conferir(bruto, sig, "v1.3.0", "v1.3.0", v1, PUB)) is not None,
           "versão igual à instalada é ignorada")
        ok(recusa(lambda: AT.conferir(bruto, sig, "v1.4.0", "v1.3.0", v1, PUB)) is not None,
           "versão mais antiga que a instalada é ignorada")
        ok(recusa(lambda: AT.conferir(bruto, sig, "v1.2.0", "v1.3.1", v1, PUB)) is not None,
           "manifesto de versão diferente da anunciada é recusado")
        ok(recusa(lambda: AT.conferir(bruto, sig, "v1.1.0", "v1.3.0", v1, PUB)) is not None,
           "abaixo da versão mínima: recusa (só o instalador)")

        def assinado(alterar):
            d = json.loads(bruto)
            alterar(d)
            b = json.dumps(d).encode()
            return b, ED.assinar(SEMENTE, b)
        for nome, alt in (("caminho para fora", lambda d: d["arquivos"].update({"../../Windows/x.dll": d["arquivos"]["motor/motor.py"]})),
                          ("caminho no estado do jogador", lambda d: d["arquivos"].update({"jogos/abc/estado.json": d["arquivos"]["motor/motor.py"]})),
                          ("preferências", lambda d: d["arquivos"].update({"configurador.json": d["arquivos"]["motor/motor.py"]})),
                          ("nome de parte com barra", lambda d: d["partes"].update({"parte-../x.zip": {"tamanho": 1, "sha256": "0" * 64}})),
                          ("formato novo", lambda d: d.update(formato=2)),
                          ("nome de dispositivo (CON)", lambda d: d["arquivos"].update({"motor/CON": d["arquivos"]["motor/motor.py"]})),
                          ("nome de dispositivo com extensão", lambda d: d["arquivos"].update({"previa/nul.png": d["arquivos"]["motor/motor.py"]})),
                          ("pasta com nome de dispositivo", lambda d: d["arquivos"].update({"conteudo/com1/a.json": d["arquivos"]["motor/motor.py"]}))):
            b, s_ = assinado(alt)
            ok(recusa(lambda: AT.conferir(b, s_, "v1.2.0", "v1.3.0", v1, PUB)) is not None, f"{nome}: manifesto recusado inteiro")

        # revisão de segurança v1.2.0 (B1): arquivo que só muda de maiúsculas é troca, nunca troca + remoção
        d = json.loads(bruto)
        d["arquivos"]["motor/Motor.py"] = d["arquivos"].pop("motor/motor.py")
        bc = json.dumps(d).encode()
        rc = AT.conferir(bc, ED.assinar(SEMENTE, bc), "v1.2.0", "v1.3.0", v1, PUB)
        ok("motor/Motor.py" in rc["trocar"] and "motor/motor.py" not in rc["remover"],
           f"só mudou a caixa: troca sem remover (trocar tem Motor.py; remover: {rc['remover']})")
        d = json.loads(bruto)
        d["arquivos"]["MOTOR/motor.py"] = d["arquivos"]["motor/motor.py"]
        bd = json.dumps(d).encode()
        ok(recusa(lambda: AT.conferir(bd, ED.assinar(SEMENTE, bd), "v1.2.0", "v1.3.0", v1, PUB)) is not None,
           "manifesto com dois caminhos que só diferem na caixa é recusado")

        print("3) Preparo")
        baixadas = os.path.join(raiz, "baixadas")
        os.makedirs(baixadas)
        for p in r["partes"]:
            shutil.copyfile(os.path.join(rel, p), os.path.join(baixadas, p))
        antes = {k: open(p, "rb").read() for k, p in AT.arquivos_do_programa(v1).items()}
        preparo = os.path.join(baixadas, "preparo")
        plano = AT.preparar(bruto, sig, "v1.2.0", "v1.3.0", v1, baixadas, preparo, PUB)
        ok(sorted(plano["trocar"]) == r["trocar"] and os.path.isfile(os.path.join(preparo, "plano.json"))
           and all(open(os.path.join(preparo, *k.split("/")), "rb").read() == open(os.path.join(v2, *k.split("/")), "rb").read()
                   for k in plano["trocar"]),
           "preparo traz exatamente os arquivos novos, iguais aos da versão nova")
        ok({k: open(p, "rb").read() for k, p in AT.arquivos_do_programa(v1).items()} == antes,
           "o programa instalado não muda no preparo")
        b2 = os.path.join(raiz, "baixadas2")
        shutil.copytree(baixadas, b2, ignore=shutil.ignore_patterns("preparo"))
        os.remove(os.path.join(b2, "parte-conteudo.zip"))
        ok(recusa(lambda: AT.preparar(bruto, sig, "v1.2.0", "v1.3.0", v1, b2, os.path.join(b2, "preparo"), PUB)) is not None,
           "parte ausente: recusa")
        ok(codigo(lambda: AT.preparar(bruto, sig, "v1.2.0", "v1.3.0", v1, b2, os.path.join(b2, "preparo"), PUB))
           == "atualizacao_recusada", "parte ausente (download que não terminou): código de recusa comum")
        b3 = os.path.join(raiz, "baixadas3")
        shutil.copytree(baixadas, b3, ignore=shutil.ignore_patterns("preparo"))
        with open(os.path.join(b3, "parte-conteudo.zip"), "r+b") as f:
            f.seek(40)
            f.write(b"X")
        ok(recusa(lambda: AT.preparar(bruto, sig, "v1.2.0", "v1.3.0", v1, b3, os.path.join(b3, "preparo"), PUB)) is not None,
           "parte adulterada: recusa")
        ok(codigo(lambda: AT.preparar(bruto, sig, "v1.2.0", "v1.3.0", v1, b3, os.path.join(b3, "preparo"), PUB))
           == "conferencia", "parte adulterada: código conferencia")
        # parte com um arquivo a mais, ainda com o sha certo no manifesto (assinado): recusa pelo conteúdo do zip
        b4 = os.path.join(raiz, "baixadas4")
        shutil.copytree(baixadas, b4, ignore=shutil.ignore_patterns("preparo"))
        zp = os.path.join(b4, "parte-conteudo.zip")
        with zipfile.ZipFile(zp, "a") as z:
            z.writestr("motor/malicioso.py", b"x")
        d = json.loads(bruto)
        d["partes"]["parte-conteudo.zip"] = {"tamanho": os.path.getsize(zp), "sha256": AT.sha_arquivo(zp)}
        b4m = json.dumps(d).encode()
        ok(recusa(lambda: AT.preparar(b4m, ED.assinar(SEMENTE, b4m), "v1.2.0", "v1.3.0", v1, b4,
                                      os.path.join(b4, "preparo"), PUB)) is not None,
           "parte com arquivo fora do manifesto: recusa")
        ok(codigo(lambda: AT.preparar(b4m, ED.assinar(SEMENTE, b4m), "v1.2.0", "v1.3.0", v1, b4,
                                      os.path.join(b4, "preparo"), PUB)) == "conferencia",
           "parte com arquivo fora do manifesto: código conferencia")

        b5 = os.path.join(raiz, "baixadas5")
        shutil.copytree(baixadas, b5, ignore=shutil.ignore_patterns("preparo"))
        real = AT.shutil.disk_usage
        AT.shutil.disk_usage = lambda p: real(p)._replace(free=1000)
        try:
            try:
                AT.preparar(bruto, sig, "v1.2.0", "v1.3.0", v1, b5, os.path.join(b5, "preparo"), PUB)
                ok(False, "sem espaço: recusa antes de extrair")
            except AT.ErroMotor as ex:
                ok(ex.codigo == "sem_espaco" and not os.listdir(os.path.join(b5, "preparo")),
                   "sem espaço: recusa antes de extrair, com código próprio")
        finally:
            AT.shutil.disk_usage = real

        print("4) Linha de comando (Python do sistema, sem rede)")
        inst = os.path.join(raiz, "instalado")
        shutil.copytree(v1, inst)
        shutil.rmtree(os.path.join(inst, "motor"))
        MT.copiar_motor(os.path.join(inst, "motor"))  # como vai no instalador (com o pck.py)
        os.remove(os.path.join(inst, "motor", "chave_atualizacoes.pub"))
        gravar(os.path.join(inst, "motor", "chave_atualizacoes.pub"), PUB.hex().encode())
        gravar(os.path.join(inst, "conteudo", "conteudo.json"),
               json.dumps({"formato": 1, "versao": "v1.2.0", "arquivos": {}, "opcoes": {}}).encode())
        pasta = os.path.join(raiz, "cli")
        os.makedirs(pasta)
        for n in [AT.MANIFESTO, AT.ASSINATURA] + list(m["partes"]):
            shutil.copyfile(os.path.join(rel, n), os.path.join(pasta, n))
        cmd = [sys.executable, os.path.join(inst, "motor", "motor.py"), "conferir-atualizacao",
               "--atualizacao", pasta, "--versao-anunciada", "v1.3.0"]
        res = json.loads(subprocess.run(cmd, capture_output=True, text=True).stdout.strip().splitlines()[-1])
        ok(res["ok"] and "parte-programa.zip" in res["partes"], "conferir-atualizacao pela linha de comando")
        cmd[2] = "preparar-atualizacao"
        res = json.loads(subprocess.run(cmd, capture_output=True, text=True).stdout.strip().splitlines()[-1])
        ok(res["ok"] and os.path.isfile(os.path.join(pasta, "preparo", "plano.json")), "preparar-atualizacao pela linha de comando")
        cmd[-1] = "v1.9.9"
        res = json.loads(subprocess.run(cmd, capture_output=True, text=True).stdout.strip().splitlines()[-1])
        ok(not res["ok"] and res["codigo"] == "atualizacao_recusada", "versão anunciada diferente: recusa com código próprio")
        cmd[-1] = "v1.3.0"
        with open(os.path.join(pasta, AT.ASSINATURA), "wb") as f:
            f.write(ED.assinar(OUTRA, open(os.path.join(pasta, AT.MANIFESTO), "rb").read()))
        res = json.loads(subprocess.run(cmd, capture_output=True, text=True).stdout.strip().splitlines()[-1])
        ok(not res["ok"] and res["codigo"] == "conferencia", "manifesto de outra chave pela linha de comando: código conferencia")

        print("4b) Aviso de versão (instalador.json + instalador.sig)")
        aviso_teste(raiz, inst, PUB)

        print("5) Conferência de publicação")
        rel_pub = {"versao": "v1.3.0", "atualizacao": {"manifesto_sha256": AT.sha_arquivo(os.path.join(rel, AT.MANIFESTO))},
                   "arquivos": dict({k: a["sha256"] for k, a in m["arquivos"].items()}, **{"motor/__pycache__/x.pyc": "0" * 64})}
        exe = os.path.join(rel, "Instalador-Yakuza-v1.3.0.exe")
        gravar(exe, b"instalador")
        sha_exe = AT.sha_arquivo(exe)
        rel_pub["avulsos"] = {}  # desde a v1.3.0-beta2 a release leva também os arquivos avulsos
        for nome in PB.AVULSOS_DA_VERSAO:
            gravar(os.path.join(rel, nome), nome.encode())
            rel_pub["avulsos"][nome] = {"tamanho": len(nome), "sha256": AT.sha_arquivo(os.path.join(rel, nome))}
        try:
            PB.conferir_atualizacao("v1.3.0", rel_pub, sha_exe, rel, PUB)
            ok(True, "release da montagem: aprovada")
        except PB.ErroPublicacao as ex:
            ok(False, f"release da montagem: aprovada ({ex})")
        for nome in ("shaders.pck", "elements.data", "outro.exe"):
            extra = os.path.join(rel, nome)
            gravar(extra, b"extra")
            try:
                PB.conferir_atualizacao("v1.3.0", rel_pub, sha_exe, rel, PUB)
                ok(False, f"release com {nome} deveria ser rejeitada")
            except PB.ErroPublicacao as ex:
                ok(nome in str(ex), f"release rejeita {nome}")
            finally:
                os.remove(extra)
        for nome, mexer in (("manifesto de outra montagem", lambda d: d["atualizacao"].update(manifesto_sha256="0" * 64)),
                            ("arquivo do programa diferente", lambda d: d["arquivos"].update({"motor/motor.py": "1" * 64}))):
            d = json.loads(json.dumps(rel_pub))
            mexer(d)
            try:
                PB.conferir_atualizacao("v1.3.0", d, sha_exe, rel, PUB)
                ok(False, f"{nome}: reprova")
            except PB.ErroPublicacao:
                ok(True, f"{nome}: reprova")
        try:
            PB.conferir_atualizacao("v1.3.0", rel_pub, "f" * 64, rel, PUB)
            ok(False, ".exe da release diferente: reprova")
        except PB.ErroPublicacao:
            ok(True, ".exe da release diferente: reprova")
        try:
            PB.conferir_atualizacao("v1.3.0", rel_pub, sha_exe, rel, ED.chave_publica(OUTRA))
            ok(False, "assinatura de outra chave: reprova")
        except PB.ErroPublicacao:
            ok(True, "assinatura de outra chave: reprova")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    for f in falhas:
        print("  -", f)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
