"""Auxiliar do prints_configurador.ps1.

    python prints_manifesto.py tesouro JOGO DESTINO.png    print sintético da Caça ao Tesouro (nunca um print real)
    python prints_manifesto.py animar QUADROS DESTINO.webp  junta os quadros (NNN_DURACAO.png) num WebP animado
    python prints_manifesto.py manifesto PASTA VERSAO      atualiza PASTA\\prints.json com os prints das abas

O manifesto guarda, por aba, o arquivo, o sha256, a versão do instalador e se o usuário aprovou. Um print que mudou
volta a "aprovado": false; um igual ao anterior mantém a aprovação.
"""
import hashlib
import json
import os
import sys
import tempfile

sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RAIZ)
import codigo  # noqa: E402,F401  (as camadas no caminho de importação)
ABAS = ("interface", "efeitos", "skins", "resolucao", "yokebones", "tesouro", "resumo")


def tesouro(jogo, destino):
    import tesouro as TS
    import tesouro_sintetico as SI
    caso = json.load(open(os.path.join(AQUI, "caca_ao_tesouro.json"), encoding="utf-8"))["sinteticos"][0]
    with tempfile.TemporaryDirectory(prefix="yakuza_prints_") as t:
        tiles = os.path.join(t, "tiles")
        TS.extrair_mapa(jogo, tiles)
        im, _ = SI.gerar(SI.Tiles(tiles), caso["ponto"], caso["escala"], lado=caso.get("lado", 380), semente=0,
                         tela=caso.get("tela"))
        im.save(destino)
    print(destino)


def tesouro_tela(jogo, destino):
    """Print sintético de tela inteira (1366×768), como o Print Screen do jogo: cena falsa e o mapa da quest no meio."""
    import random
    from PIL import Image, ImageDraw, ImageFont
    import tesouro as TS
    import tesouro_sintetico as SI
    caso = json.load(open(os.path.join(AQUI, "caca_ao_tesouro.json"), encoding="utf-8"))["sinteticos"][0]
    with tempfile.TemporaryDirectory(prefix="yakuza_prints_") as t:
        tiles = os.path.join(t, "tiles")
        TS.extrair_mapa(jogo, tiles)
        quest, _ = SI.gerar(SI.Tiles(tiles), caso["ponto"], caso["escala"], lado=caso.get("lado", 380), semente=0, tela=24)
    # a faixa de 24 px em volta tem a linha de chat do gerador de teste (fonte sem acentos): fica só a moldura
    ImageDraw.Draw(quest).rectangle((0, quest.height - 20, quest.width, quest.height), fill=(34, 38, 30))
    try:
        fonte = ImageFont.truetype("arial.ttf", 14)
    except OSError:
        fonte = ImageFont.load_default()
    rnd = random.Random(7)
    tela = Image.new("RGB", (1366, 768), (46, 58, 40))
    d = ImageDraw.Draw(tela)
    for y in range(0, 768, 4):  # céu e chão, sem nada do jogo real
        c = (70 + y // 12, 92 + y // 14, 70) if y > 380 else (90 + y // 8, 118 + y // 9, 140 + y // 10)
        d.rectangle((0, y, 1366, y + 4), fill=c)
    for _ in range(60):
        x, y = rnd.randint(0, 1366), rnd.randint(380, 768)
        d.ellipse((x, y, x + rnd.randint(20, 60), y + rnd.randint(30, 90)), fill=(30, 50 + rnd.randint(0, 30), 28))
    d.rectangle((8, 640, 420, 760), fill=(10, 10, 10))
    d.text((16, 650), "[Sistema] Bem-vindo ao The Classic PW 1.2.6", fill=(230, 200, 90), font=fonte)
    d.text((16, 670), "[Geral] Fulano: alguém viu o baú?", fill=(235, 235, 200), font=fonte)
    tela.paste(quest, ((1366 - quest.width) // 2, (768 - quest.height) // 2 - 30))
    tela.save(destino)
    print(destino)


def yokebone(ini, destino, nome, pasta):
    """Arquivo .yokebone (o formato do Configurador) com o .ini dado, para a animação de importar."""
    import aparencias as AP
    d = AP.descrever(pasta)
    conteudo = open(ini, "rb").read().decode("ascii")
    with open(destino, "w", encoding="utf-8") as f:
        json.dump({"formato": AP.FORMATO, "nome": nome, "classe": d["classe"], "sexo": d["sexo"], "ini": conteudo}, f,
                  ensure_ascii=False, indent=1)
    print(destino)


def animar(quadros, destino):
    """Quadros NNN_DURACAO.png (duração em ms) -> WebP animado, com perdas e laço infinito (GIF: só 256 cores).
    Quadros de outro tamanho (a janela de recorte da Caça ao Tesouro) são centralizados no tamanho do primeiro."""
    from PIL import Image
    arqs = sorted(f for f in os.listdir(quadros) if f.lower().endswith(".png"))
    if len(arqs) < 2:
        raise SystemExit(f"poucos quadros em {quadros}")
    imagens = [Image.open(os.path.join(quadros, f)).convert("RGB") for f in arqs]
    w, h = imagens[0].size
    for i, im in enumerate(imagens):
        if im.size != (w, h):
            im = im.copy()
            im.thumbnail((w, h), Image.LANCZOS)
            fundo = Image.new("RGB", (w, h), (5, 4, 4))
            fundo.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
            imagens[i] = fundo
    duracoes = [int(os.path.splitext(f)[0].split("_")[1]) for f in arqs]
    imagens[0].save(destino, "WEBP", save_all=True, append_images=imagens[1:], duration=duracoes, loop=0, quality=80,
                    method=6)
    print(f"{destino}: {len(imagens)} quadros, {os.path.getsize(destino) // 1024} KB")


def manifesto(pasta, versao, geradas=None):
    """geradas: abas gravadas agora (padrão: todas); as outras ficam como estavam no prints.json."""
    arq = os.path.join(pasta, "prints.json")
    antigo = json.load(open(arq, encoding="utf-8")).get("abas", {}) if os.path.isfile(arq) else {}
    geradas = list(ABAS) if geradas is None else geradas
    fora = [a for a in geradas if a not in ABAS]
    if fora or not geradas:
        raise SystemExit(f"abas desconhecidas: {fora}; use {', '.join(ABAS)}")
    abas, mudaram = {}, []
    for aba in ABAS:
        if aba not in geradas:
            if aba not in antigo:
                raise SystemExit(f"a aba {aba} não foi gerada agora e não está no prints.json: gere todas as abas")
            abas[aba] = antigo[aba]
            continue
        # animação (.webp) ou print fixo (.png); só um dos dois pode existir
        achados = [f"{aba}{e}" for e in (".webp", ".png") if os.path.isfile(os.path.join(pasta, f"{aba}{e}"))]
        if len(achados) != 1:
            raise SystemExit(f"a aba {aba} precisa de um print (.png) ou de uma animação (.webp), e só um: {achados}")
        caminho = os.path.join(pasta, achados[0])
        sha = hashlib.sha256(open(caminho, "rb").read()).hexdigest()
        igual = antigo.get(aba, {}).get("sha256") == sha
        abas[aba] = {"arquivo": achados[0], "sha256": sha, "versao": versao,
                     "aprovado": bool(igual and antigo[aba].get("aprovado"))}
        if not igual:
            mudaram.append(aba)
    with open(arq, "w", encoding="utf-8") as f:
        json.dump({"nota": "Prints das abas do Configurador para a página (instalador\\testes\\prints_configurador.ps1). "
                           "\"aprovado\" só vira true com a aprovação do usuário.", "abas": abas}, f, ensure_ascii=False,
                  indent=2)
    print("prints novos ou alterados (aguardam aprovação): " + (", ".join(mudaram) or "nenhum"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["tesouro"]:
        tesouro(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["tesouro_tela"]:
        tesouro_tela(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["yokebone"]:
        yokebone(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
    elif sys.argv[1:2] == ["animar"]:
        animar(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["manifesto"]:
        manifesto(sys.argv[2], sys.argv[3], sys.argv[4].split(",") if len(sys.argv) > 4 else None)
    else:
        raise SystemExit(__doc__)
