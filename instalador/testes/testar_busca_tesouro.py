"""Testes da busca da Caça ao Tesouro (Configurador, compilação de teste) com prints sintéticos e reais.

    python instalador/testes/testar_busca_tesouro.py [--sem-compilar]

- Sintéticos: gerados na hora a partir dos tiles do surfaces.pck do jogo da máquina (tema.json -> caminhos.jogo),
  extraídos pelo comando extrair-mapa do motor. A coordenada achada tem de ficar a no máximo 1 do ponto usado nos
  casos bons, e a classificação (confiável, duvidoso, falha) tem de ser a esperada.
- Aceitação: os quatro prints reais em entradas\\caca_ao_tesouro\\ (fora do git). Coordenada a no máximo 1 do X
  esperado, baú dentro do raio 5, resultado confiável; com e sem a dica de escala.
Os dois pulam, com aviso, sem o surfaces.pck ou sem os prints. Nenhuma imagem é gravada fora da pasta temporária.
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(AQUI)
RAIZ = os.path.dirname(INST)
sys.path.insert(0, INST)
sys.path.insert(0, os.path.join(INST, "motor"))
sys.path.insert(0, RAIZ)
import montar as MT  # noqa: E402
import projeto as PJ  # noqa: E402
import tesouro as TS  # noqa: E402
import tesouro_sintetico as SI  # noqa: E402

falhas = []
avisos = []


def ok(cond, msg):
    print(("  ok    " if cond else "  FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


def jogo():
    for arq in ("local.json", "tema.json"):
        p = os.path.join(RAIZ, "tema_yakuza", arq)
        if os.path.isfile(p):
            c = (json.load(open(p, encoding="utf-8")).get("caminhos") or {})
            if c.get("jogo") and os.path.isfile(os.path.join(c["jogo"], "surfaces.pck")):
                return c["jogo"]
    return None


def compilar():
    if "--sem-compilar" in sys.argv:
        p = os.path.join(MT.SAIDA, "configurador_teste", "ConfiguradorYakuza.exe")
        if os.path.isfile(p):
            return p
    versao = "v0.0.0"
    return os.path.join(MT.compilar_configurador(versao, teste=True), "ConfiguradorYakuza.exe")


def rodar(exe, lista, tiles, pasta):
    arq_lista, arq_saida = os.path.join(pasta, "lista.json"), os.path.join(pasta, "resultado.json")
    json.dump(lista, open(arq_lista, "w", encoding="utf-8"))
    t0 = time.time()
    r = subprocess.run([exe, "--tesouro", arq_lista, tiles, arq_saida], timeout=1800)
    if r.returncode or not os.path.isfile(arq_saida):
        raise SystemExit(f"a busca de teste falhou (código {r.returncode})")
    return json.load(open(arq_saida, encoding="utf-8")), time.time() - t0


def png_bomba(caminho, lado=25000):
    """PNG pequeno em bytes (cinza, todo zero) e enorme em pixels: a 'bomba de pixels' da revisão de segurança."""
    import struct
    import zlib

    def bloco(tipo, dados):
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)
    comp = zlib.compressobj(9)
    linha = bytes(lado + 1)
    idat = b"".join(comp.compress(linha) for _ in range(lado)) + comp.flush()
    with open(caminho, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", lado, lado, 8, 0, 0, 0, 0))
                + bloco(b"IDAT", idat) + bloco(b"IEND", b""))


def main():
    casos = json.load(open(os.path.join(AQUI, "caca_ao_tesouro.json"), encoding="utf-8"))
    tol, raio = casos["tolerancia_x"], casos["raio_busca"]
    pasta_jogo = jogo()
    print("caça ao tesouro: busca")
    if not pasta_jogo:
        print("  aviso: sem o surfaces.pck do jogo (tema.json -> caminhos.jogo); testes da busca pulados")
        return 0
    exe = compilar()
    t = tempfile.mkdtemp(prefix="yakuza_tesouro_")
    try:
        tiles = os.path.join(t, "tiles")
        TS.extrair_mapa(pasta_jogo, tiles)
        ger = SI.Tiles(tiles)
        lista, esperado = [], []
        for i, c in enumerate(casos["sinteticos"]):
            arq = os.path.join(t, f"sintetico_{i:02d}.png")
            if c.get("tipo") == "nao_mapa":
                SI.nao_mapa(semente=i).save(arq)
                ponto = None
            else:
                im, _ = SI.gerar(ger, c["ponto"], c["escala"], lado=c.get("lado", 380), semente=i, tela=c.get("tela"))
                im.save(arq)
                ponto = c["ponto"]
            lista.append({"imagem": arq, "dica": None})
            esperado.append(("sintetico", c, ponto))
        reais = [r for r in casos["reais"] if os.path.isfile(os.path.join(PJ.ENTRADAS, "caca_ao_tesouro", r["arquivo"]))]
        if len(reais) < len(casos["reais"]):
            avisos.append(f"faltam {len(casos['reais']) - len(reais)} prints reais em entradas\\caca_ao_tesouro\\")
        for dica in (None, 1.12):
            for r in reais:
                lista.append({"imagem": os.path.join(PJ.ENTRADAS, "caca_ao_tesouro", r["arquivo"]), "dica": dica})
                esperado.append(("real", r, dica))
        # tela inteira (Print Screen do jogo em tela cheia): a pré-seleção recorta a janela da quest antes da busca
        for r in casos.get("tela_inteira", []):
            arq = os.path.join(PJ.ENTRADAS, "caca_ao_tesouro", r["arquivo"])
            if os.path.isfile(arq):
                lista.append({"imagem": arq, "dica": None})
                esperado.append(("inteira", r, None))
        # revisão de segurança v1.2.0 (S3): imagem enorme em pixels é recusada pelo tamanho, sem decodificar
        bomba = os.path.join(t, "bomba.png")
        png_bomba(bomba)
        lista.append({"imagem": bomba, "dica": None})
        esperado.append(("bomba", {"nome": "bomba de pixels"}, os.path.getsize(bomba)))
        # (B6) caminho de rede: recusado antes de qualquer acesso (o Windows mandaria as credenciais); GIF: formato fora da lista
        lista.append({"imagem": "\\\\127.0.0.1\\yakuza_teste_nao_existe\\print.png", "dica": None})
        esperado.append(("rede", {"nome": "caminho de rede"}, None))
        gif = os.path.join(t, "imagem.gif")
        with open(gif, "wb") as f:
            f.write(b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00"
                    b",\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")
        lista.append({"imagem": gif, "dica": None})
        esperado.append(("gif", {"nome": "GIF"}, None))
        res, seg = rodar(exe, lista, tiles, t)
        print(f"  ({len(lista)} buscas em {seg:.0f} s; mapa montado em {res['ms_mapa']} ms)")
        tempos = []
        for (tipo, c, extra), r in zip(esperado, res["resultados"]):
            if tipo == "rede":
                ok("rede" in r.get("erro", ""), f"caminho de rede recusado sem acesso: {r.get('erro')}")
                continue
            if tipo == "gif":
                ok("não é uma imagem" in r.get("erro", ""), f"GIF recusado (só PNG, JPG e BMP): {r.get('erro')}")
                continue
            if tipo == "bomba":
                ok("grande demais" in r.get("erro", ""),
                   f"imagem de 25000×25000 pixels ({extra / 1e6:.1f} MB no disco) recusada pelo tamanho: {r.get('erro')}")
                continue
            if "erro" in r:
                ok(False, f"{c.get('nome') or c.get('arquivo')}: erro {r['erro']}")
                continue
            tempos.append(r["ms"])
            if tipo == "sintetico":
                nome, esp = c["nome"], c["esperado"]
                classe = "confiavel" if r["confiavel"] else ("duvidoso" if r["achou"] else "falha")
                if esp == "confiavel":
                    dist = math.hypot(r["x"] - extra[0], r["y"] - extra[1])
                    ok(classe == "confiavel" and dist <= tol and r["x_reconhecido"],
                       f"sintético {nome}: {r['x']:.1f} {r['y']:.1f} (ponto {extra[0]} {extra[1]}, dist {dist:.1f}), "
                       f"{classe}, pico {r['pico']:.2f}/{r['segundo']:.2f}")
                elif esp == "duvidoso":
                    ok(classe in ("duvidoso", "falha"),
                       f"sintético {nome}: não é apresentado como certo ({classe}, pico {r['pico']:.2f}/{r['segundo']:.2f})")
                else:
                    ok(classe == "falha" or not r["confiavel"],
                       f"sintético {nome}: nenhuma coordenada certa ({classe}, pico {r['pico']:.2f})")
            elif tipo == "inteira":
                ex = c["x_esperado"]
                dist = math.hypot(r["x"] - ex[0], r["y"] - ex[1])
                ok(r.get("tela_inteira") and r["confiavel"] and dist <= tol,
                   f"tela inteira {c['arquivo']}: janela {r.get('janela')}, {r['x']:.1f} {r['y']:.1f} (X {dist:.1f}), pico {r['pico']:.2f}")
            else:
                if extra is None:
                    ok(not r.get("tela_inteira"), f"real {c['arquivo']}: já é o mapa, sem janela de recorte")
                ex, bau = c["x_esperado"], c["bau"]
                dist = math.hypot(r["x"] - ex[0], r["y"] - ex[1])
                dbau = math.hypot(r["x"] - bau[0], r["y"] - bau[1])
                ok(r["confiavel"] and dist <= tol and dbau <= raio,
                   f"real {c['arquivo']} ({'dica ' + str(extra) if extra else 'sem dica'}): {r['x']:.1f} {r['y']:.1f} "
                   f"(X {dist:.1f}, baú {dbau:.1f}), pico {r['pico']:.2f}, {r['ms']} ms")
        if tempos:
            print(f"  tempo por busca: máximo {max(tempos) / 1000:.1f} s, mediana {sorted(tempos)[len(tempos) // 2] / 1000:.1f} s")
    finally:
        shutil.rmtree(t, ignore_errors=True)
    for a in avisos:
        print(f"  aviso: {a}")
    print(f"\n{'TUDO CERTO' if not falhas else f'{len(falhas)} FALHAS'}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
