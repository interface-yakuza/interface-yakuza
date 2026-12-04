"""Testes das extensões (.yakext): leitura, assinatura, validação, importar/remover e aplicação pelo motor.

    python testar_extensoes.py

Usa uma chave de teste (não a do projeto). O que grava vai para pasta temporária.
"""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
sys.path.insert(0, INST)
sys.path.insert(0, os.path.join(INST, "motor"))
sys.path.insert(0, AQUI)
import _base  # noqa: E402,F401
import ed25519 as ED  # noqa: E402
import extensoes as X  # noqa: E402
import extensao_exemplo as EX  # noqa: E402

SEMENTE = bytes(range(32))
CHAVE = ED.chave_publica(SEMENTE)
OUTRA = bytes(range(1, 33))
falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def manifesto(**k):
    m = {"formato": 1, "id": "teste", "nome": "Extensão de teste", "versao": "1.0.0", "interfaces": ["v1"],
         "opcoes": {"ligado": {"valores": [False, True], "padrao": False, "texto": "Recurso de teste", "aba": "efeitos"}},
         "operacoes": [{"op": "solto", "destino": "gfx\\textures\\teste_ext\\a.txt", "arquivo": "a.bin",
                        "se": {"ligado": True}}]}
    m.update(k)
    return m


def gerar(m=None, dados=None, semente=SEMENTE):
    return X.gerar_bytes(m or manifesto(), dados if dados is not None else {"a.bin": b"conteudo solto"}, semente)


def refazer_zip(bruto, trocar=None, extra=None, tirar=()):
    """Copia o zip trocando/acrescentando/tirando arquivos sem refazer a assinatura."""
    entrada = zipfile.ZipFile(io.BytesIO(bruto))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for i in entrada.infolist():
            if i.filename in tirar:
                continue
            d = (trocar or {}).get(i.filename, entrada.read(i.filename))
            z.writestr(i, d)
        for n, d in (extra or {}).items():
            z.writestr(n, d)
    return buf.getvalue()


def recusa(bruto, codigo=None, texto=None, chave=CHAVE):
    try:
        X.ler_bytes(bruto, chave)
    except X.ErroExtensao as ex:
        return (codigo is None or ex.codigo == codigo) and (texto is None or texto in ex.mensagem)
    return False


def t_leitura():
    print("leitura e assinatura")
    e = X.ler_bytes(gerar(), CHAVE)
    ok(e.id == "teste" and e.versao == "1.0.0" and e.dados["a.bin"] == b"conteudo solto", "extensão válida é lida")
    ok(gerar() == gerar(), "mesmo conteúdo dá o mesmo arquivo")
    b = gerar()
    z = zipfile.ZipFile(io.BytesIO(b))
    d = bytearray(z.read("a.bin"))
    d[0] ^= 1
    ok(recusa(refazer_zip(b, trocar={"a.bin": bytes(d)}), "extensao_alterada", X.ALTERADA), "byte trocado num dado")
    ok(recusa(gerar(semente=OUTRA), "extensao_alterada"), "assinada por outra chave")
    outra = zipfile.ZipFile(io.BytesIO(gerar(manifesto(versao="9.0.0"))))
    ok(recusa(refazer_zip(b, trocar={"extensao.json": outra.read("extensao.json")}), "extensao_alterada"),
       "manifesto trocado (assinatura de outro)")
    ok(recusa(refazer_zip(b, tirar=("assinatura.bin",))), "sem assinatura")
    ok(recusa(refazer_zip(b, extra={"leia.txt": b"x"}), "extensao_recusada", "não listado"), "arquivo extra no zip")
    ok(recusa(refazer_zip(b, extra={"script.py": b"import os"}), "extensao_recusada"), "código dentro do zip (não listado)")
    ok(recusa(gerar(dados={"a.bin": b"x", "b.dll": b"MZ"}), "extensao_recusada", "b.dll"), "código listado como dado")
    ok(recusa(refazer_zip(b, extra={"../fora.bin": b"x"}), "extensao_recusada"), "caminho para fora dentro do zip")
    ok(recusa(b"nao e zip", "extensao_recusada"), "arquivo que não é zip")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zz:
        for i in z.infolist():
            zz.writestr(i, z.read(i.filename))
        li = zipfile.ZipInfo("link")
        li.external_attr = (0o120777 << 16)
        zz.writestr(li, b"/etc/passwd")
    ok(recusa(buf.getvalue(), "extensao_recusada"), "link dentro do zip")


def t_manifesto():
    print("manifesto e operações")
    fora = manifesto(operacoes=[{"op": "solto", "destino": "..\\..\\Windows\\algo.txt", "arquivo": "a.bin"}])
    ok(recusa(gerar(fora), "extensao_recusada", "..\\\\..\\\\Windows"), "caminho para fora da pasta do jogo (diz o caminho)")
    for d in ("C:\\Windows\\a.txt", "\\a.txt", "gfx\\a.exe", "elementclient.exe", "a\\..\\b.txt", "shaders.pck",
              "data\\elements.data"):
        ok(recusa(gerar(manifesto(operacoes=[{"op": "solto", "destino": d, "arquivo": "a.bin"}]))),
           f"destino recusado: {d}")
    # revisão de segurança v1.2.0 (S1/S2): nomes de dispositivo do Windows e só formatos de dados nos soltos
    for d in ("gfx\\CON", "gfx\\nul.txt", "gfx\\com1.dds", "gfx\\LPT9.tga", "CONOUT$.txt", "gfx\\plugin.asi",
              "gfx\\x.ocx", "gfx\\filtro.ax", "gfx\\leia.md", "gfx\\sem_extensao", "gfx\\a.dds:fluxo"):
        ok(recusa(gerar(manifesto(operacoes=[{"op": "solto", "destino": d, "arquivo": "a.bin"}]))),
           f"destino recusado (segurança): {d}")
    ok(not recusa(gerar(manifesto(operacoes=[{"op": "solto", "destino": "gfx\\textures\\x.dds", "arquivo": "a.bin"}]))),
       "destino com formato de dados continua aceito (.dds)")
    ok(recusa(gerar(manifesto(operacoes=[{"op": "solto", "destino": "gfx\\a.txt", "arquivo": "CON.bin"}]),
                {"CON.bin": b"x"})), "arquivo de dados com nome de dispositivo é recusado")
    import _base as B
    ok(all(B.nome_reservado(n) for n in ("COM\u00b9", "lpt\u00b3.txt", "CONIN$", "nul.tar.gz")) and not B.nome_reservado("console"),
       "nomes de dispositivo com índice sobrescrito (COM¹) e CONIN$ reconhecidos; 'console' não")
    ok(recusa(gerar(manifesto(operacoes=[{"op": "solto", "destino": "gfx\\COM\u00b9.gfx", "arquivo": "a.bin"}]))),
       "destino COM¹.gfx recusado")
    # zip com milhares de entradas: recusado pela contagem do registro final, antes de abrir o zip
    import time
    muitos = io.BytesIO()
    with zipfile.ZipFile(muitos, "w", zipfile.ZIP_STORED) as z:
        for k in range(20000):
            z.writestr(f"{k:x}", b"")
    t0 = time.time()
    rec = recusa(muitos.getvalue(), texto="arquivos demais")
    ok(rec and time.time() - t0 < 1.0, f"zip com 20000 entradas recusado em {time.time() - t0:.2f} s, antes de abrir o zip")
    ok(recusa(b"nao e zip" * 10, texto="não é uma extensão"), "arquivo sem registro final de zip é recusado")
    # índice de camada que descomprime para um tamanho enorme (só com a chave): recusado sem esgotar a memória
    import zlib as Z
    bomba = Z.compress(b"[" + b" " * (8 * 2**20) + b"]", 9)
    mb = manifesto(operacoes=[{"op": "camada", "pacote": "shaders.pck", "indice": "c.idx", "dados": "c.dados"}])
    ok(recusa(gerar(mb, {"c.idx": bomba, "c.dados": b"x"}), texto="índice da camada inválido"),
       "índice de camada que descomprime para mais que o limite é recusado")
    for i in ("con", "nul", "com1", "lpt3"):
        ok(recusa(gerar(manifesto(id=i))), f"id com nome de dispositivo é recusado: {i}")
    ok(recusa(gerar(manifesto(formato=3)), "instalador_velho", "mais novo"), "formato novo pede instalador novo")
    ok(recusa(gerar(manifesto(operacoes=[{"op": "rodar", "arquivo": "a.bin"}])), "instalador_velho"),
       "operação desconhecida pede instalador novo")
    ok(recusa(gerar(manifesto(operacoes=[{"op": "camada", "pacote": "..\\x.pck", "indice": "a.bin", "dados": "a.bin"}]))),
       "pacote fora da lista")
    ok(recusa(gerar(manifesto(operacoes=[{"op": "solto", "destino": "a\\b.txt", "arquivo": "falta.bin"}]))),
       "operação cita arquivo ausente")
    ok(recusa(gerar(manifesto(operacoes=[{"op": "solto", "destino": "a\\b.txt", "arquivo": "a.bin",
                                          "se": {"outra": True}}]))), "condição com opção inexistente")
    ok(recusa(gerar(manifesto(id="Com Espaço"))), "id inválido")
    idx, dados = X.camada_de_entradas({"shaders\\teste\\a.txt": b"abc" * 100})
    m = manifesto(operacoes=[{"op": "camada", "pacote": "shaders.pck", "indice": "c.idx", "dados": "c.dados"}])
    ok(X.ler_bytes(gerar(m, {"c.idx": idx, "c.dados": dados}), CHAVE).operacoes[0]["pacote"] == "shaders.pck",
       "camada válida")
    item = {"id": 7, "nome": "Item", "id_antes_do_nome": 4, "campo_depois_do_nome": 64, "antes": "a.ecm", "depois": "b" * 200}
    ok(recusa(gerar(manifesto(operacoes=[{"op": "campos_por_item", "itens": [item]}]), {})), "valor longo demais")


def t_pasta():
    print("importar, listar e remover")
    raiz = tempfile.mkdtemp(prefix="yakuza_ext_")
    try:
        pasta = os.path.join(raiz, "extensoes")
        arq = os.path.join(raiz, "a.yakext")

        def escrever(b):
            with open(arq, "wb") as f:
                f.write(b)
            return arq

        r = X.importar(pasta, escrever(gerar()), chave=CHAVE)
        ok(r["anterior"] is None and os.path.isfile(os.path.join(pasta, "teste.yakext")), "importação aceita e copiada")
        ativas, avisos, sit = X.carregar(pasta, "v1", CHAVE)
        ok(len(ativas) == 1 and not avisos and sit[0]["situacao"] == "ativa", "listada como ativa")
        r = X.importar(pasta, escrever(gerar(manifesto(versao="1.1.0"))), chave=CHAVE)
        ok(r["anterior"] == "1.0.0", "mais nova substitui")
        try:
            X.importar(pasta, escrever(gerar(manifesto(versao="1.0.5"))), chave=CHAVE)
            ok(False, "mais velha pede confirmação")
        except X.ErroExtensao as ex:
            ok(ex.codigo == "confirmar" and X.ler(os.path.join(pasta, "teste.yakext"), CHAVE).versao == "1.1.0",
               "mais velha pede confirmação e não troca")
        X.importar(pasta, escrever(gerar(manifesto(versao="1.0.5"))), aceitar=True, chave=CHAVE)
        ok(X.ler(os.path.join(pasta, "teste.yakext"), CHAVE).versao == "1.0.5", "mais velha com confirmação troca")
        antes = os.listdir(pasta)
        try:
            X.importar(pasta, escrever(gerar(semente=OUTRA)), chave=CHAVE)
        except X.ErroExtensao:
            pass
        ok(os.listdir(pasta) == antes and X.ler(os.path.join(pasta, "teste.yakext"), CHAVE).versao == "1.0.5",
           "recusada: nada é copiado")
        ativas, avisos, sit = X.carregar(pasta, "v2", CHAVE)
        ok(not ativas and sit[0]["situacao"] == "incompativel" and avisos, "interface incompatível fica desligada com aviso")
        # revisão de segurança v1.2.0 (M1): extensão revogada pelo autor
        guardada = X.ler(os.path.join(pasta, "teste.yakext"), CHAVE)
        rev = os.path.join(pasta, X.REVOGADAS)
        with open(rev, "w", encoding="utf-8") as f:
            json.dump(["nao-e-hash", "A" * 64, 5, guardada.revogacao], f)
        ok(X.revogadas(pasta) == {guardada.revogacao}, "lista de revogadas: só SHA-256 em hexadecimal minúsculo vale")
        with open(os.path.join(pasta, "revogadas.json"), "w", encoding="utf-8") as f:  # lista das versões até a v1.2.1
            json.dump(["f" * 64], f)
        ok("f" * 64 not in X.revogadas(pasta), "a lista antiga (revogadas.json, de avisos sem assinatura) não é lida")
        os.remove(os.path.join(pasta, "revogadas.json"))
        ativas, avisos, sit = X.carregar(pasta, "v1", CHAVE)
        ok(not ativas and sit[0]["situacao"] == "revogada" and "revogada pelo autor" in avisos[0],
           "extensão revogada fica desligada com aviso")
        try:
            X.importar(pasta, escrever(guardada.bruto), aceitar=True, chave=CHAVE)
            ok(False, "importar extensão revogada é recusado")
        except X.ErroExtensao as ex:
            ok("revogada pelo autor" in ex.mensagem, "importar extensão revogada é recusado")
        X.importar(pasta, escrever(gerar(manifesto(versao="1.2.0"))), chave=CHAVE)
        ativas, avisos, sit = X.carregar(pasta, "v1", CHAVE)
        ok(len(ativas) == 1 and ativas[0].versao == "1.2.0", "versão nova (manifesto diferente) não fica revogada")
        with open(rev, "w", encoding="utf-8") as f:
            f.write("{quebrado")
        ok(X.revogadas(pasta) == set(), "lista corrompida é lida como vazia, sem erro")
        os.remove(rev)
        X.importar(pasta, escrever(guardada.bruto), aceitar=True, chave=CHAVE)
        p = os.path.join(pasta, "teste.yakext")
        b = bytearray(open(p, "rb").read())
        b[-30] ^= 0xFF
        with open(p, "wb") as f:
            f.write(bytes(b))
        ativas, avisos, sit = X.carregar(pasta, "v1", CHAVE)
        ok(not ativas and sit[0]["situacao"] == "alterada" and avisos, "alterada depois de importada fica de fora com aviso")
        r = X.remover(pasta, "teste")
        ok(r["removida"] == "teste" and not os.listdir(pasta), "remover")
        try:
            X.remover(pasta, "..\\x")
            ok(False, "id inválido ao remover")
        except X.ErroExtensao:
            ok(True, "id inválido ao remover é recusado")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)


# ------------------------------------------------------------------ aplicação pelo motor

ITEM = {"id": 4242, "nome": "Item de teste", "id_antes_do_nome": 4, "campo_depois_do_nome": 64,
        "antes": "models\\chao\\saco.ecm", "depois": "shaders\\teste_ext\\saco_grande.ecm"}
SOLTO = "gfx\\textures\\teste_ext\\a.txt"
ENTRADA = "gfx\\teste_ext\\entrada.dat"


def elements_falso():
    """Cabeçalho + um registro com id, nome (UTF-16) e o campo de chão de 128 bytes a 64 bytes do nome."""
    nome = ITEM["nome"].encode("utf-16le") + b"\0\0"
    reg = (4242).to_bytes(4, "little") + nome
    reg += b"\0" * (64 - len(nome)) + ITEM["antes"].encode("gbk").ljust(128, b"\0") + b"\0" * 32
    return bytes.fromhex("91000030") + b"x" * 100 + reg + b"y" * 50


def ext_teste(versao="1.0.0", interfaces=("v1",)):
    idx, dados = X.camada_de_entradas({ENTRADA: b"entrada da extensao " * 20})
    se = {"ligado": True}
    m = manifesto(versao=versao, interfaces=list(interfaces), operacoes=[
        {"op": "camada", "pacote": "gfx.pck", "indice": "c.idx", "dados": "c.dados", "se": se},
        {"op": "campos_por_item", "texto": "o recurso de teste", "itens": [ITEM], "se": se},
        {"op": "solto", "destino": SOLTO, "arquivo": "a.bin", "se": se}])
    return gerar(m, {"c.idx": idx, "c.dados": dados, "a.bin": b"conteudo solto"})


def t_motor():
    print("aplicação pelo motor")
    import testar_motor as TM
    N, E = TM.N, TM.E
    raiz = tempfile.mkdtemp(prefix="yakuza_ext_motor_")
    try:
        cena = TM.Cena(raiz)
        pasta = os.path.join(raiz, "extensoes")
        os.makedirs(pasta)
        arq = os.path.join(raiz, "teste.yakext")
        with open(arq, "wb") as f:
            f.write(ext_teste())
        X.importar(pasta, arq, chave=CHAVE)

        def anexar(versao="v1"):
            ativas, avisos, _s = X.carregar(pasta, versao, CHAVE)
            cena.ct[versao].anexar_extensoes(ativas)
            return avisos

        def novo_jogo():
            j = cena.jogo()
            with open(os.path.join(j, "data", "elements.data"), "wb") as f:
                f.write(elements_falso())
            return j

        def foto(j):
            r = {}
            for raiz_, _d, fs in os.walk(j):
                for n in fs:
                    p = os.path.join(raiz_, n)
                    r[os.path.relpath(p, j)] = (TM.sha(p), os.stat(p).st_mtime_ns)
            return r

        def conteudo(f):
            return {k: v[0] for k, v in f.items()}

        def mot(j, **k):
            return cena.motor(j, **k)

        anexar()
        ok("teste.ligado" in cena.ct["v1"].opcoes and cena.ct["v1"].opcoes_padrao()["teste.ligado"] is False,
           "opção da extensão aparece desligada no conteúdo")
        # referência: jogo instalado sem a extensão
        jr = novo_jogo()
        cena.ct["v1"].anexar_extensoes([])
        mot(jr).aplicar({})
        sem = conteudo(foto(jr))
        anexar()
        j = novo_jogo()
        f0 = foto(j)
        mot(j).aplicar({})
        ok(conteudo(foto(j)) == sem, "importada e desligada: jogo igual ao de quem nunca importou")
        r = mot(j).aplicar({"teste.ligado": True})
        el = open(os.path.join(j, "data", "elements.data"), "rb").read()
        off = el.find(ITEM["nome"].encode("utf-16le")) + 64
        ok(el[off:off + 128] == ITEM["depois"].encode("gbk").ljust(128, b"\0") and len(el) == len(elements_falso()),
           "ligada: campo do item trocado no elements.data")
        ok(TM.entradas(os.path.join(j, "gfx.pck")).get(ENTRADA) == b"entrada da extensao " * 20,
           "ligada: entrada nova no gfx.pck (camada da extensão)")
        ok(open(os.path.join(j, SOLTO), "rb").read() == b"conteudo solto", "ligada: arquivo solto gravado")
        st = mot(j).est.ler()
        ok(st["extensoes"] == {"teste": "1.0.0"} and st["opcoes"]["teste.ligado"] is True, "estado guarda a extensão e a opção")
        mot(j).aplicar({"teste.ligado": False})
        ok(conteudo(foto(j)) == sem, "desligada de novo: volta byte a byte ao jogo sem a extensão")
        mot(j).aplicar({"teste.ligado": True})
        shutil.copyfile(os.path.join(cena.srv, "gfx.pck"), os.path.join(j, "gfx.pck"))  # o launcher reparou
        mot(j).aplicar(None)
        ok(TM.entradas(os.path.join(j, "gfx.pck")).get(ENTRADA) is not None, "reparar reaplica a camada da extensão")
        mot(j).desfazer()
        ok(conteudo(foto(j)) == conteudo(f0), "desfazer com a extensão aplicada volta ao original")
        # remover a extensão e aplicar: igual a quem nunca importou, com as mesmas escolhas públicas
        mot(j).aplicar({"teste.ligado": True})
        X.remover(pasta, "teste")
        anexar()
        mot(j).aplicar(None)
        ok(conteudo(foto(j)) == sem and "teste.ligado" not in mot(j).est.ler()["opcoes"],
           "remover a extensão e aplicar: igual a quem nunca importou")
        # alterada depois de importada: ignorada com aviso, o resto é aplicado
        X.importar(pasta, arq, chave=CHAVE)
        anexar()
        j2 = novo_jogo()
        mot(j2).aplicar({"teste.ligado": True})
        p = os.path.join(pasta, "teste.yakext")
        alterado = refazer_zip(open(p, "rb").read(), trocar={"a.bin": b"conteudo trocado"})
        with open(p, "wb") as f:
            f.write(alterado)
        avisos = anexar()
        mot(j2).aplicar(None)
        ok(avisos and conteudo(foto(j2)) == sem, "alterada depois de importada: ignorada com aviso, resto aplicado sem ela")
        # interface incompatível: desligada com aviso
        with open(arq, "wb") as f:
            f.write(ext_teste(versao="1.1.0", interfaces=("v9",)))
        X.importar(pasta, arq, chave=CHAVE)
        avisos = anexar()
        ok(avisos and not cena.ct["v1"].extensoes, "interface incompatível: desligada com aviso")
        # interrupções em todos os pontos ao ligar e ao desligar
        with open(arq, "wb") as f:
            f.write(ext_teste(versao="1.2.0"))
        X.importar(pasta, arq, chave=CHAVE)
        anexar()
        for nome, antes, depois in (("ligar", {}, {"teste.ligado": True}), ("desligar", {"teste.ligado": True}, {})):
            pontos = []
            jj = novo_jogo()
            mot(jj).aplicar(antes)
            mot(jj, gancho=pontos.append).aplicar(depois)
            fim = conteudo(foto(jj))
            ruins = []
            alvo = [i for i, pt in enumerate(pontos) if not pt.startswith("dados:") or i % 5 == 0]
            for i in alvo:
                jj = novo_jogo()
                mot(jj).aplicar(antes)
                ini = foto(jj)
                cont = [0]

                def gancho(_p, i=i):
                    cont[0] += 1
                    if cont[0] - 1 == i:
                        raise N.Interrupcao()
                try:
                    mot(jj, gancho=gancho).aplicar(depois)
                    ruins.append((i, "não interrompeu"))
                    continue
                except N.Interrupcao:
                    pass
                m = mot(jj)
                if m.recuperar() != "revertida" or foto(jj) != ini:
                    ruins.append((i, pontos[i]))
                    continue
                mot(jj).aplicar(depois)
                if conteudo(foto(jj)) != fim:
                    ruins.append((i, pontos[i], "repetição"))
                shutil.rmtree(os.path.dirname(jj), ignore_errors=True)
            ok(not ruins and len(alvo) > 3, f"interrupções ao {nome}: {len(alvo)} pontos voltam byte a byte {ruins[:3]}")
        cena.ct["v1"].anexar_extensoes([])
        _ = E
    finally:
        shutil.rmtree(raiz, ignore_errors=True)


def t_cli():
    print("linha de comando")
    import subprocess
    raiz = tempfile.mkdtemp(prefix="yakuza_ext_cli_")
    try:
        arq = os.path.join(raiz, "teste.yakext")
        with open(arq, "wb") as f:
            f.write(gerar())  # assinada com a chave de teste, não com a do instalador

        def cli(*args):
            r = subprocess.run([sys.executable, os.path.join(INST, "motor", "motor.py"), "--estado", raiz, *args],
                               capture_output=True)
            linhas = [json.loads(x) for x in r.stdout.decode("utf-8").splitlines() if x.strip()]
            return r.returncode, linhas[-1]
        rc, r = cli("importar-extensao", "--arquivo", arq)
        ok(rc == 1 and r["codigo"] == "extensao_alterada" and not os.path.isdir(os.path.join(raiz, "extensoes")),
           "importar pela linha de comando: outra chave é recusada e nada é copiado")
        rc, r = cli("remover-extensao", "--id", "teste")
        ok(rc == 1 and r["codigo"] == "extensao_ausente", "remover extensão não importada")
        rc, r = cli("importar-extensao")
        ok(rc == 1 and r["codigo"] == "extensao_recusada", "importar sem arquivo")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)




def t_formato2():
    print("formato 2: abas, nomes, prévias e condições")
    ext = X.ler_bytes(EX.gerar(), CHAVE)
    ok(ext.abas == [{"id": "bau", "titulo": "Baú"}, {"id": "luzes", "titulo": "Luzes"}]
       and ext.descrever()["abas"] == ext.abas, "abas declaradas chegam ao Configurador")
    ok(ext.opcoes["destaque"]["nomes"]["10x"] == "Enorme (10x)", "nomes por valor")

    def com(alterar, dados=None, **kw):
        m = EX.manifesto()
        alterar(m)
        return X.gerar_bytes(m, dados or EX.dados(), SEMENTE)

    def tirar_f2(m):
        m["formato"] = 1
    ok(recusa(com(tirar_f2), texto="formato 2"), "formato 1 com abas é recusado")
    for campo in ("nomes", "previas"):
        def f1(m, campo=campo):
            m["formato"] = 1
            m.pop("abas")
            for o in m["opcoes"].values():
                o["aba"] = "efeitos"
                if campo == "nomes":
                    o.pop("previas", None)
                else:
                    o.pop("nomes", None)
            m["operacoes"] = [op for op in m["operacoes"] if not isinstance(list(op.get("se", {}).values())[0], dict)]
        ok(recusa(com(f1), texto="formato 2"), f"formato 1 com '{campo}' é recusado")

    def f1_cond(m):
        m["formato"] = 1
        m.pop("abas")
        for o in m["opcoes"].values():
            o["aba"] = "efeitos"
            o.pop("nomes", None)
            o.pop("previas", None)
    ok(recusa(com(f1_cond)), "formato 1 com condição nova é recusado")
    casos = {
        "aba não declarada": lambda m: m["opcoes"]["cor"].update(aba="outra"),
        "aba com id do instalador": lambda m: m["abas"].append({"id": "skins", "titulo": "X"}) or m["abas"].pop(1),
        "três abas": lambda m: m["abas"].append({"id": "terceira", "titulo": "Terceira"}),
        "título longo": lambda m: m["abas"][0].update(titulo="x" * 25),
        "nome de valor longo": lambda m: m["opcoes"]["cor"]["nomes"].update(azul="y" * 41),
        "nome de valor inexistente": lambda m: m["opcoes"]["cor"]["nomes"].update(verde="Verde"),
        "prévia de arquivo ausente": lambda m: m["opcoes"]["destaque"]["previas"].update({"5x": "nao_tem.png"}),
        "condição um_de vazia": lambda m: m["operacoes"][0].update(se={"destaque": {"um_de": []}}),
        "condição com valor inexistente": lambda m: m["operacoes"][0].update(se={"destaque": {"diferente_de": "3x"}}),
        "condição desconhecida": lambda m: m["operacoes"][0].update(se={"destaque": {"maior_que": "5x"}}),
    }
    for nome, alt in casos.items():
        ok(recusa(com(alt)), f"recusa: {nome}")
    d = EX.dados()
    d["previa_5x.png"] = b"isto nao e imagem"
    ok(recusa(com(lambda m: None, d), texto="previa_5x.png"), "prévia que não é imagem é recusada, com o nome do arquivo")
    d = EX.dados()
    d["previa_5x.png"] = EX.png(3000, 10)
    ok(recusa(com(lambda m: None, d), texto="2048"), "prévia de 3000 px é recusada, com o limite")
    jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xc0\x00\x11\x08\x00\x40\x00\x80" + b"\x00" * 20
    ok(X.tamanho_imagem(jpeg) == (128, 64) and X.tamanho_imagem(EX.png(30, 20)) == (30, 20), "tamanho de PNG e JPEG pelo cabeçalho")
    # condições aplicadas
    op_um, op_10, op_cor = ext.operacoes
    vale = lambda op, **o: ext._vale(op, {ext.chave(k): v for k, v in o.items()})  # noqa: E731
    ok(vale(op_um, destaque="7x") and not vale(op_um, destaque="desligado"), "um_de: vale para 7x, não para desligado")
    ok(vale(op_10, destaque="10x") and not vale(op_10, destaque="7x"), "valor simples continua sendo igual a")
    ok(vale(op_cor, cor="azul") and not vale(op_cor, cor="vermelha"), "diferente_de")
    # prévias extraídas, no info, e limpas ao remover ou trocar de versão
    raiz = tempfile.mkdtemp(prefix="yakuza_ext2_")
    try:
        pasta = os.path.join(raiz, "extensoes")
        arq = os.path.join(raiz, "e.yakext")
        open(arq, "wb").write(EX.gerar())
        X.importar(pasta, arq, chave=CHAVE)
        ativas, _av, sit = X.carregar(pasta, "v1", CHAVE)
        op = ativas[0].opcoes_no_conteudo()["exemplo.destaque"]
        caminhos = op["previas"]
        ok(set(caminhos) == {"5x", "7x", "10x"} and all(os.path.isfile(c) for c in caminhos.values())
           and os.path.dirname(caminhos["5x"]) == os.path.join(pasta, "previas", "exemplo", "1.0.0")
           and open(caminhos["10x"], "rb").read() == EX.dados()["previa_10x.png"],
           "prévias extraídas para extensoes\\previas\\<id>\\<versão> e entregues no info")
        ok(sit[0]["abas"][0]["titulo"] == "Baú", "abas na situação das extensões")
        m2 = EX.manifesto()
        m2["versao"] = "1.1.0"
        open(arq, "wb").write(X.gerar_bytes(m2, EX.dados(), SEMENTE))
        X.importar(pasta, arq, chave=CHAVE)
        X.carregar(pasta, "v1", CHAVE)
        ok(not os.path.isdir(os.path.join(pasta, "previas", "exemplo", "1.0.0"))
           and os.path.isdir(os.path.join(pasta, "previas", "exemplo", "1.1.0")), "versão nova: as prévias antigas somem")
        X.remover(pasta, "exemplo")
        ok(not os.path.isdir(os.path.join(pasta, "previas", "exemplo")), "remover apaga as prévias")
    finally:
        shutil.rmtree(raiz, ignore_errors=True)
    # formato 1 continua igual
    ok(X.ler_bytes(gerar(), CHAVE).abas == [] and "previas" not in X.ler_bytes(gerar(), CHAVE).opcoes_no_conteudo()["teste.ligado"],
       "formato 1 continua aceito, sem abas nem prévias")


TESTES = [t_leitura, t_manifesto, t_pasta, t_motor, t_cli, t_formato2]


def main():
    for t in TESTES:
        t()
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    for f in falhas:
        print("  - " + f)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
