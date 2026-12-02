"""Testes dos extras do Configurador (aparências; resolução), em uma pasta temporária. Não toca no jogo.

    python testar_extras.py
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
sys.path.insert(0, os.path.join(INST, "motor"))
import _base  # noqa: E402,F401
from _base import ErroMotor  # noqa: E402
import aparencias as A  # noqa: E402
import resolucao as RS  # noqa: E402

JOGOS_REAIS = glob.glob("C:/The Classic Games*/The Classic PW 1.*/userdata/character/customize/[0-7][01]/*.ini")
falhas = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def codigo(f):
    try:
        f()
    except ErroMotor as ex:
        return ex.codigo, ex
    return None, None


def amostra(variar=0, sem=()):
    linhas = []
    for s, ks in A.CHAVES:
        linhas.append(f"[{s}]")
        for i, k in enumerate(ks):
            if (s, k) in sem:
                continue
            v = -1234567 if s == "Color" else 100 + i + variar
            linhas.append(f"{k} = {v}")
        linhas.append("")
    return "\r\n".join(linhas).encode("ascii")


def jogo_falso(base):
    jogo = os.path.join(base, "jogo")
    for p in [f"{c}{s}" for c in range(8) for s in range(2)]:
        os.makedirs(os.path.join(jogo, A.SUBPASTA, p))
        open(os.path.join(jogo, A.SUBPASTA, p, "dir"), "wb").close()
    return jogo


def gravar(p, dados):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(dados)


def t_validacao():
    print("validação")
    ok(A.validar(amostra()).endswith("\r\n"), "amostra válida, termina em CRLF")
    ok(A.validar(amostra().replace(b"\r\n", b"\n")).count("\r\n") > 100, "LF vira CRLF")
    ok(codigo(lambda: A.validar(amostra(sem={("Eye", "idThirdEye")})))[0] is None, "sem idThirdEye (1.4.4) aceita")
    casos = {
        "vazio": b"",
        "texto qualquer": b"ola mundo\r\n",
        "seção estranha": amostra() + b"[Virus]\r\nx = 1\r\n",
        "chave estranha": amostra().replace(b"[Body]\r\n", b"[Body]\r\nfootScale = 1\r\n"),
        "valor não numérico": amostra().replace(b"scaleUp = 100", b"scaleUp = abc"),
        "valor enorme": amostra().replace(b"scaleUp = 100", b"scaleUp = 99999999999"),
        "chave repetida": amostra().replace(b"scaleUp = 100", b"scaleUp = 100\r\nscaleUp = 1"),
        "falta chave": amostra(sem={("YokeBone", "scaleYokeBone")}),
        "grande demais": amostra() + b"\r\n" * 3000,
        "não ASCII": amostra().replace(b"[3Parts]", b"[3Parts\xe9]"),
        "binário": bytes(range(256)) * 4,
    }
    for nome, dados in casos.items():
        c, ex = codigo(lambda d=dados: A.validar(d))
        ok(c == "aparencia_invalida" and ex.mensagem, f"inválido ({nome}): {ex.mensagem if ex else 'aceito!'}")
    if JOGOS_REAIS:
        ruins = [f for f in JOGOS_REAIS if codigo(lambda f=f: A.validar(open(f, "rb").read()))[0]]
        ok(not ruins, f"{len(JOGOS_REAIS)} aparências reais válidas ({len(ruins)} recusadas)")
    else:
        print("  (sem aparências reais neste PC: pulado)")


def t_classes(base):
    print("classes e sexos")
    ok(A.descrever("31")["nome_classe"] == "Feiticeira" and A.descrever("31")["nome_sexo"] == "feminino", "31 = Feiticeira feminina")
    ok(A.descrever("40")["nome_classe"] == "Bárbaro" and A.descrever("00")["nome_classe"] == "Guerreiro", "00 e 40")
    ok(not A.descrever("20")["existe_1_2_6"] and not A.descrever("30")["existe_1_2_6"], "20 e 30 não existem na 1.2.6")
    ok(codigo(lambda: A.descrever("80"))[0] == "pasta_aparencia" and codigo(lambda: A.descrever("..\\x"))[0],
       "pasta desconhecida recusada")
    jogo = jogo_falso(base)
    destino = os.path.join(base, "exportados")
    os.makedirs(destino)
    for p in A.PASTAS_1_2_6:
        gravar(os.path.join(jogo, A.SUBPASTA, p, f"ap{p}.ini"), amostra(int(p)))
    lista = A.listar(jogo)
    ok(sorted((x["pasta"], x["nome"]) for x in lista) == [(p, f"ap{p}") for p in A.PASTAS_1_2_6]
       and all(x["valida"] for x in lista), "lista agrupa por pasta, ignora o arquivo dir")
    outro = jogo_falso(os.path.join(base, "outro"))
    for p in A.PASTAS_1_2_6:
        arq = A.exportar(jogo, p, f"ap{p}", destino)["arquivo"]
        r = A.importar(outro, arq, lista=[])
        final = os.path.join(outro, A.SUBPASTA, p, f"ap{p}.ini")
        ok(r["pasta"] == p and open(final, "rb").read() == A.validar(amostra(int(p))).encode(), f"ida e volta em {p}")


def t_exportado(base):
    print("arquivo exportado")
    jogo = jogo_falso(base)
    gravar(os.path.join(jogo, A.SUBPASTA, "71", "rosa.ini"), amostra())
    arq = A.exportar(jogo, "71", "rosa", os.path.join(base, "rosa" + A.EXTENSAO))["arquivo"]
    j = json.load(open(arq, encoding="utf-8"))
    ok(set(j) == {"formato", "nome", "classe", "sexo", "ini"}, "só formato, nome, classe, sexo e ini")
    texto = open(arq, encoding="utf-8").read().lower()
    pc = [x for x in (os.environ.get("USERNAME", "").lower(), os.environ.get("COMPUTERNAME", "").lower(),
                      base.lower().replace("\\", "\\\\"), "the classic") if x and x in texto]
    ok(not pc, f"nenhum dado do PC no arquivo ({pc})")
    ok(codigo(lambda: A.exportar(jogo, "71", "rosa", os.path.join(jogo, "x" + A.EXTENSAO)))[0] == "destino_invalido",
       "exportar para dentro do jogo recusado")
    ok(codigo(lambda: A.exportar(jogo, "71", "nao_existe", base))[0] == "aparencia_ausente", "aparência ausente")
    r = A.exportar(jogo, "71", "rosa", os.path.join(base, "rosa_site.ini"))
    ok(r["formato"] == "ini" and open(r["arquivo"], "rb").read() == A.validar(amostra()).encode(), "exportar .ini puro (o dos sites)")
    r = A.importar(jogo_falso(os.path.join(base, "outro")), r["arquivo"], pasta="71", lista=[])
    ok(r["nome"] == "rosa_site", ".ini exportado volta pela importação")
    antes = sorted(os.listdir(os.path.join(jogo, A.SUBPASTA, "71")))
    A.exportar(jogo, "71", "rosa", base)
    ok(sorted(os.listdir(os.path.join(jogo, A.SUBPASTA, "71"))) == antes, "exportar não muda a pasta do jogo")
    for nome, txt in {"danificado": "{nao json", "formato 2": json.dumps(dict(j, formato=2)),
                      "classe 9": json.dumps(dict(j, classe=9)), "ini ruim": json.dumps(dict(j, ini="x = 1"))}.items():
        p = os.path.join(base, nome + A.EXTENSAO)
        gravar(p, txt.encode())
        c, _ = codigo(lambda p=p: A.importar(jogo, p, lista=[]))
        ok(c == "aparencia_invalida", f"exportado inválido ({nome}) não grava")
    ok(len(os.listdir(os.path.join(jogo, A.SUBPASTA, "71"))) == 2, "nada gravado pelos inválidos")


def t_importar(base):
    print("importar")
    jogo = jogo_falso(base)
    pasta71 = os.path.join(jogo, A.SUBPASTA, "71")
    gravar(os.path.join(pasta71, "rosa.ini"), amostra(1))
    exp = A.exportar(jogo, "71", "rosa", os.path.join(base, "rosa" + A.EXTENSAO))["arquivo"]
    # nome repetido
    gravar(os.path.join(pasta71, "rosa.ini"), amostra(2))
    c, ex = codigo(lambda: A.importar(jogo, exp, lista=[]))
    ok(c == "nome_existente" and ex.sugestao == "rosa 2", f"nome repetido pergunta (sugestão {getattr(ex, 'sugestao', None)})")
    ok(open(os.path.join(pasta71, "rosa.ini"), "rb").read() == amostra(2), "nada sobrescrito sem resposta")
    r = A.importar(jogo, exp, nome=ex.sugestao, lista=[])
    ok(os.path.isfile(os.path.join(pasta71, "rosa 2.ini")) and r["nome"] == "rosa 2", "grava com outro nome")
    raiz = os.path.join(base, "estado")
    r = A.importar(jogo, exp, substituir=True, raiz=raiz, lista=[])
    ok(open(os.path.join(pasta71, "rosa.ini"), "rb").read() == A.validar(amostra(1)).encode(), "substitui quando pedido")
    ok(r["anterior"] and open(r["anterior"], "rb").read() == amostra(2) and not r["anterior"].startswith(jogo),
       "anterior guardada fora da pasta do jogo")
    # outra classe
    c, ex = codigo(lambda: A.importar(jogo, exp, pasta="61", lista=[]))
    ok(c == "outra_classe" and "Sacerdote feminino" in ex.mensagem, "outra classe avisa")
    ok(not os.listdir(os.path.join(jogo, A.SUBPASTA, "61"))[1:], "nada gravado sem confirmar")
    A.importar(jogo, exp, pasta="61", aceitar_outra=True, lista=[])
    ok(os.path.isfile(os.path.join(jogo, A.SUBPASTA, "61", "rosa.ini")), "grava em outra classe com confirmação")
    # .ini solto
    solto = os.path.join(base, "solto", "yoke rosa.ini")
    gravar(solto, amostra(3))
    ok(codigo(lambda: A.importar(jogo, solto, lista=[]))[0] == "falta_classe", ".ini solto pede classe e sexo")
    r = A.importar(jogo, solto, pasta="11", lista=[])
    ok(r["nome"] == "yoke rosa" and os.path.isfile(os.path.join(jogo, A.SUBPASTA, "11", "yoke rosa.ini")), ".ini solto importado")
    # jogo aberto
    exe = os.path.join(jogo, "ElementClient.exe")
    c, _ = codigo(lambda: A.importar(jogo, solto, pasta="10", lista=[(1, "elementclient.exe", exe)]))
    ok(c == "jogo_aberto" and len(os.listdir(os.path.join(jogo, A.SUBPASTA, "10"))) == 1, "jogo aberto impede")
    # nomes perigosos
    pasta10 = os.path.join(jogo, A.SUBPASTA, "10")
    for nome, esperado in (("..\\..\\fora", None), ("CON", "nome_invalido"), ("dir", "nome_invalido"),
                           ("  ", "nome_invalido"), ("a/b", None)):
        c, _ = codigo(lambda n=nome: A.importar(jogo, solto, pasta="10", nome=n, substituir=True, raiz=base, lista=[]))
        todos = [os.path.dirname(f) for f in glob.glob(os.path.join(base, "**", "*.ini"), recursive=True)
                 if os.path.basename(f) in ("fora.ini", "ab.ini", "b.ini", "CON.ini", "dir.ini")]
        ok(c == esperado and all(d == pasta10 for d in todos), f"nome {nome!r} não sai da pasta ({c})")
    ok(not [f for f in os.listdir(os.path.join(jogo, A.SUBPASTA, "10")) if f.endswith(".yakuza_tmp")], "sem temporários")


def t_cli(base):
    print("linha de comando")
    jogo = jogo_falso(base)
    gravar(os.path.join(jogo, A.SUBPASTA, "60", "arqueiro.ini"), amostra())
    cmd = [sys.executable, os.path.join(INST, "motor", "motor.py"), "--jogo", jogo, "--estado", os.path.join(base, "e")]

    def rodar(*args):
        p = subprocess.run(cmd + list(args), capture_output=True)
        return p.returncode, json.loads(p.stdout.decode("utf-8").strip().splitlines()[-1])

    rc, r = rodar("aparencias")
    ok(rc == 0 and [x["nome"] for x in r["aparencias"]] == ["arqueiro"] and len(r["pastas"]) == 10, "aparencias")
    rc, r = rodar("exportar-aparencia", "--pasta", "60", "--nome", "arqueiro", "--destino", base)
    ok(rc == 0 and r["arquivo"].endswith("arqueiro" + A.EXTENSAO), "exportar-aparencia")
    rc, r = rodar("ler-aparencia", "--arquivo", os.path.join(base, "arqueiro" + A.EXTENSAO))
    ok(rc == 0 and r["nome"] == "arqueiro" and r["pasta"] == "60" and "ini" not in r, "ler-aparencia (sem devolver o conteúdo)")
    gravar(os.path.join(base, "ruim.ini"), b"x = 1\r\n")
    rc, r = rodar("ler-aparencia", "--arquivo", os.path.join(base, "ruim.ini"))
    ok(rc == 1 and r["codigo"] == "aparencia_invalida", "ler-aparencia recusa arquivo inválido")
    rc, r = rodar("importar-aparencia", "--arquivo", os.path.join(base, "arqueiro" + A.EXTENSAO))
    ok(rc == 1 and r["codigo"] == "nome_existente" and r["sugestao"] == "arqueiro 2", "importar repetido devolve sugestão")
    rc, r = rodar("importar-aparencia", "--arquivo", os.path.join(base, "arqueiro" + A.EXTENSAO), "--pasta", "61")
    ok(rc == 1 and r["codigo"] == "outra_classe", "importar em outra classe pede --aceitar")
    rc, r = rodar("importar-aparencia", "--arquivo", os.path.join(base, "arqueiro" + A.EXTENSAO), "--pasta", "61", "--aceitar")
    ok(rc == 0 and r["pasta"] == "61", "importar com --aceitar")
    rc, r = rodar("excluir-aparencia", "--pasta", "61", "--nome", "arqueiro")
    ok(rc == 0 and os.path.isfile(r["copia"]) and not os.path.exists(os.path.join(jogo, A.SUBPASTA, "61", "arqueiro.ini")),
       "excluir-aparencia guarda a cópia")


def t_excluir(base):
    print("excluir")
    jogo = jogo_falso(base)
    arq = os.path.join(jogo, A.SUBPASTA, "31", "rosa.ini")
    gravar(arq, amostra())
    antes = open(arq, "rb").read()
    exe = os.path.join(jogo, "ElementClient.exe")
    c, _ = codigo(lambda: A.excluir(jogo, "31", "rosa", raiz=base, lista=[(1, "elementclient.exe", exe)]))
    ok(c == "jogo_aberto" and os.path.isfile(arq), "jogo aberto impede a exclusão")
    for nome in ("..\\..\\fora", "a/b", "", "nao existe"):
        c, _ = codigo(lambda n=nome: A.excluir(jogo, "31", n, raiz=base, lista=[]))
        ok(c == "aparencia_ausente", f"nome {nome!r} recusado")
    ok(codigo(lambda: A.excluir(jogo, "3x", "rosa", raiz=base, lista=[]))[0] == "pasta_aparencia", "pasta desconhecida recusada")
    r = A.excluir(jogo, "31", "rosa", raiz=base, lista=[])
    ok(not os.path.exists(arq) and open(r["copia"], "rb").read() == antes
       and os.path.dirname(r["copia"]).endswith(os.path.join("aparencias_anteriores", "31")), "excluída, com a cópia guardada")
    ok([x["nome"] for x in A.listar(jogo)] == [], "some da lista")


# Cópia do SystemSettings.ini real (1.2.6, 26/11/2026), com uma seção de outro cliente no fim.
INI = ("[Info]\r\ncard = NVIDIA GeForce RTX 5060\r\ndriver = nvldumd.dll\r\n\r\n[Video]\r\nLevel = 4\r\n"
       "RenderWid = 2560\r\nRenderHei = 1000\r\nTexDetail = 0\r\nFullScreen = 0\r\nWideScreen = 0\r\n"
       "ScaleUI = 0\r\nGamma = 100\r\n\r\n[Audio]\r\nSoundVol = 3\r\n\r\n[TC144]\r\nRenderWid = 77\r\n").encode()


def t_resolucao(base):
    print("resolução")
    jogo = os.path.join(base, "jogo")
    ini = os.path.join(jogo, "userdata", "SystemSettings.ini")
    ok(codigo(lambda: RS.ler(jogo))[0] == "sem_configuracao", "arquivo ausente: orienta abrir o jogo")
    ok(codigo(lambda: RS.gravar(jogo, 1920, 1080, True, lista=[]))[0] == "sem_configuracao"
       and not os.path.exists(os.path.join(jogo, "userdata")), "arquivo ausente: nada é criado")
    gravar(ini, INI)
    ok(RS.ler(jogo) == {"largura": 2560, "altura": 1000, "tela_cheia": False, "escala_ligada": False, "fator": 1.3, "brilho": 100,
                        "pode_voltar": False}, "lê a resolução, o modo e a escala")
    ok(RS.fator(1366, 768) == 1.0 and RS.fator(1920, 1080) == 1.41 and RS.fator(800, 600) == 0.78, "fator da escala")
    exe = os.path.join(jogo, "ElementClient.exe")
    ok(codigo(lambda: RS.gravar(jogo, 1920, 1080, True, lista=[(1, "ElementClient.exe", exe)]))[0] == "jogo_aberto"
       and open(ini, "rb").read() == INI, "jogo aberto: nada é gravado")
    for l, a in ((100, 1080), (1920, 99999), (1920.5, 1080)):
        ok(codigo(lambda l=l, a=a: RS.gravar(jogo, l, a, True, lista=[]))[0] == "resolucao_invalida", f"recusa {l}x{a}")
    r = RS.gravar(jogo, 1920, 1080, True, lista=[])
    novo = open(ini, "rb").read()
    ok(r["mudou"] and r["largura"] == 1920 and r["tela_cheia"] and r["pode_voltar"], "troca para 1920x1080 tela cheia")
    ok(novo == INI.replace(b"RenderWid = 2560", b"RenderWid = 1920").replace(b"RenderHei = 1000", b"RenderHei = 1080")
       .replace(b"FullScreen = 0", b"FullScreen = 1"), "resto do arquivo intacto (inclusive a outra seção)")
    ok(open(RS.backup(jogo), "rb").read() == INI, "anterior guardado em .yakuza")
    ok(not RS.gravar(jogo, 1920, 1080, True, lista=[])["mudou"] and open(RS.backup(jogo), "rb").read() == INI,
       "mesma resolução: nada muda")
    # o jogo mexe em outra coisa depois; voltar só devolve as três chaves
    gravar(ini, novo.replace(b"SoundVol = 3", b"SoundVol = 9"))
    ok(codigo(lambda: RS.voltar(jogo, lista=[(1, "elementclient.exe", "")]))[0] == "jogo_aberto", "voltar com jogo aberto")
    r = RS.voltar(jogo, lista=[])
    ok(open(ini, "rb").read() == INI.replace(b"SoundVol = 3", b"SoundVol = 9") and not r["pode_voltar"]
       and not os.path.exists(RS.backup(jogo)), "voltar devolve a resolução e o modo, e mantém o resto")
    ok(codigo(lambda: RS.voltar(jogo, lista=[]))[0] == "sem_anterior", "sem anterior para voltar")
    # escala da interface (caixa "Tamanho")
    gravar(ini, INI)
    r = RS.gravar(jogo, 1920, 1080, False, lista=[], escala=True)
    ok(r["escala_ligada"] and r["fator"] == 1.41 and open(ini, "rb").read() == INI.replace(b"RenderWid = 2560", b"RenderWid = 1920")
       .replace(b"RenderHei = 1000", b"RenderHei = 1080").replace(b"ScaleUI = 0", b"ScaleUI = 1"), "liga a escala junto")
    r = RS.gravar(jogo, 1920, 1080, False, lista=[])
    ok(not r["mudou"] and r["escala_ligada"], "sem pedir, a escala fica como está")
    RS.voltar(jogo, lista=[])
    ok(open(ini, "rb").read() == INI, "voltar devolve a escala também")
    sem = INI.replace(b"ScaleUI = 0\r\n", b"")
    gravar(ini, sem)
    ok(RS.ler(jogo)["escala_ligada"] is None, "arquivo sem ScaleUI: escala desconhecida")
    ok(codigo(lambda: RS.gravar(jogo, 1920, 1080, False, lista=[], escala=True))[0] == "configuracao_estranha"
       and open(ini, "rb").read() == sem, "sem ScaleUI no arquivo: não inventa a chave")
    ok(RS.gravar(jogo, 1600, 900, False, lista=[])["mudou"], "sem ScaleUI, a resolução ainda troca")
    os.remove(RS.backup(jogo))
    gravar(ini, b"[Video]\r\nLevel = 1\r\n")
    ok(codigo(lambda: RS.gravar(jogo, 1920, 1080, True, lista=[]))[0] == "configuracao_estranha", "arquivo sem as chaves")
    m = RS.modos_do_monitor()
    ok(m["janela_max"][0] > 0 and all(len(x) == 2 for x in m["tela_cheia"] + m["comuns"]), "modos do monitor")
    mon = m["monitores"]
    ok(mon and mon[0]["principal"] and [x["numero"] for x in mon] == list(range(1, len(mon) + 1))
       and mon[0]["janela_max"] == m["janela_max"] and all(x["janela_max"][1] < x["altura"] for x in mon),
       f"monitores: o principal primeiro, cada um com a sua área ({[(x['largura'], x['altura']) for x in mon]})")
    # linha de comando
    gravar(ini, INI)
    cmd = [sys.executable, os.path.join(INST, "motor", "motor.py"), "--jogo", jogo, "--estado", os.path.join(base, "e")]
    p = subprocess.run(cmd + ["gravar-resolucao", "--largura", "1600", "--altura", "900", "--tela-cheia", "0"],
                       capture_output=True)
    r = json.loads(p.stdout.decode("utf-8").strip().splitlines()[-1])
    ok(p.returncode == 0 and r["largura"] == 1600 and r["refazer_radar"] is False, "gravar-resolucao (sem interface: sem radar)")
    p = subprocess.run(cmd + ["voltar-resolucao"], capture_output=True)
    ok(p.returncode == 0 and open(ini, "rb").read() == INI, "voltar-resolucao")


def main():
    base = tempfile.mkdtemp(prefix="yakuza_extras_")
    try:
        t_validacao()
        for i, t in enumerate((t_classes, t_exportado, t_importar, t_excluir, t_cli, t_resolucao)):
            os.makedirs(os.path.join(base, str(i)))
            t(os.path.join(base, str(i)))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print(f"\n{'TUDO OK' if not falhas else str(len(falhas)) + ' FALHA(S)'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
