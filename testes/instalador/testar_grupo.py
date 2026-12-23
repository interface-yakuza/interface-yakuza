"""Troca as artes em uma cópia do jogo usando o pacote montado do Configurador.

Uso: python testes/testar_grupo.py --pacote ../saida/instalador/pacote
Com --anterior, começa com o Dragão aplicado pelo pacote anterior.
"""
import argparse
import io
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image
from testar_pacotes_reais import E, G, P, PJ, pck


def ler(pasta, pacote, nome):
    with pck.Pck(str(pasta / pacote)) as arquivo:
        return arquivo.read_name(nome)


def conferir_entrada(jogo, base):
    """Conferir o resultado no PCK, inclusive comandos, áreas clicáveis e links ocultos."""
    comum = r"surfaces\0zig\bag\botao_vermelho_fosco.tga"
    assert ler(jogo, "surfaces.pck", comum) == ler(base, "surfaces.pck", comum)
    texturas = set()
    for janela, total in (("login", 3), ("manage", 3), ("manage2", 3)):
        nome = f"interfaces\\{janela}.xml"
        def botoes(pasta):
            xml = ler(pasta, "interfaces.pck", nome).decode("utf-16").lstrip("\ufeff")
            return ET.fromstring(xml).findall("STILLIMAGEBUTTON")
        antes, depois = botoes(base), botoes(jogo)
        assert len(antes) == len(depois)
        for a, b in zip(antes, depois):
            assert a.attrib == b.attrib
            if b.get("Name").startswith(("Btn_Link", "Btn_Camera")):
                assert ET.tostring(a) == ET.tostring(b)
                continue
            assert a.find("Text").get("String") == b.find("Text").get("String")
            estados = set()
            for tag in ("FrameUpImage", "FrameOnHoverImage", "FrameDownImage"):
                arquivo = b.find("Resource/" + tag).get("FileName")
                assert arquivo.startswith("0zig\\entrada\\")
                dados = ler(jogo, "surfaces.pck", "surfaces\\" + arquivo)
                im = Image.open(io.BytesIO(dados)).convert("RGBA")
                assert im.size == (int(b.get("Width")), int(b.get("Height")))
                assert im.getpixel((im.width // 2, im.height // 2))[3] == 255
                estados.add(dados)
                texturas.add(arquivo)
            assert len(estados) == 3
            total -= 1
        assert total == 0
    assert len(texturas) == 18


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pacote", type=Path, default=Path(PJ.SAIDA_INSTALADOR) / "pacote")
    parser.add_argument("--anterior", type=Path)
    args = parser.parse_args()
    servidor = Path(G.SERVIDOR)
    info = json.loads((args.pacote / "conteudo/conteudo.json").read_bytes())
    base = Path(PJ.DIST_PUBLICA) / info["versao"]
    xml = r"interfaces\teammain.xml"
    def janela(pasta):
        # O cliente guarda este XML com dois marcadores de ordem de bytes.
        return ET.fromstring(ler(pasta, "interfaces.pck", xml).decode("utf-16").lstrip("\ufeff"))

    modelo = janela(base)
    frame = modelo.find(".//*[@Name='Edit_01']//FrameImage").get("FileName")
    textura = "surfaces\\" + frame.lower()
    # arte do grupo de antes da camada padrão, de onde a montagem faz o Torii e os outros estilos
    torii = (base / "visual_base" / "layout_grupo_titulo.tga").read_bytes()
    imagens = {}
    with tempfile.TemporaryDirectory(prefix="yakuza_grupo_") as tmp:
        raiz = Path(tmp)
        jogo = raiz / servidor.name
        (jogo / "data").mkdir(parents=True)
        for nome in (*P.PACOTES, "ElementClient.exe", "data/elements.data", "../config.ini"):
            shutil.copy2(servidor / nome, jogo / nome)

        def executar(pacote, cmd, *extras):
            r = subprocess.run([pacote / "python/python.exe", pacote / "motor/motor.py", cmd,
                                "--jogo", jogo, "--estado", raiz / "estado", *extras], capture_output=True)
            resposta = json.loads(r.stdout.decode("utf-8").splitlines()[-1])
            assert resposta["ok"], resposta.get("mensagem")
            return resposta

        if args.anterior:
            executar(args.anterior, "aplicar", "--opcoes", json.dumps({"grupo": "dragao"}))
            assert executar(args.pacote, "situacao")["opcoes"]["grupo"] == "dragao"
        for estilo in ("dragao", "nenhuma", "katanas", "torii", "nenhuma", "dragao", "torii"):
            executar(args.pacote, "aplicar", "--opcoes", json.dumps({"grupo": estilo}))
            atual = janela(jogo)
            arte = ler(jogo, "surfaces.pck", textura)
            im = Image.open(io.BytesIO(arte)).convert("RGBA")
            assert int(atual.get("Height")) == im.height + 1
            assert int(atual.find(".//*[@Name='Edit_01']").get("Height")) == im.height
            atual.set("Height", modelo.get("Height"))
            painel = ".//*[@Name='Edit_01']"
            atual.find(painel).set("Height", modelo.find(painel).get("Height"))
            assert ET.tostring(atual) == ET.tostring(modelo), "Controles alterados em " + estilo
            titulo = (0, 0, im.width, 24)
            origem = Image.open(io.BytesIO(torii)).convert("RGBA")
            assert im.size == (207, {"torii": 102, "katanas": 92, "dragao": 84, "nenhuma": 27}[estilo])
            if estilo != "nenhuma":
                apoio = im.crop((0, im.height - 10, im.width, im.height)).getchannel("A")
                esquerda, _, direita, _ = apoio.getbbox()
                assert esquerda >= 12 and direita <= im.width - 12
                assert all(apoio.crop((68, y, 139, y + 1)).getbbox() for y in range(9))
            esperado = Image.new("RGBA", (im.width, 24))
            esperado.paste(origem.crop(titulo), (-5, 0))
            assert im.crop(titulo).tobytes() == esperado.tobytes()
            with Image.open(args.pacote / "previa/visual/grupo_mascote" / (estilo + ".png")) as previa:
                assert previa.size == (207, 118)
                topo = (118 - im.height) // 2
                assert previa.crop((0, topo, 207, topo + im.height)).tobytes() == im.tobytes()
            desenho = im.crop((0, 24, im.width, im.height)).getchannel("A").getbbox()
            assert (desenho is None) == (estilo == "nenhuma")
            if estilo == "nenhuma":
                assert im.height == 27
            if estilo == "torii":
                portal = (0, 24, 207, 68)
                assert im.crop(portal).tobytes() == origem.crop(portal).tobytes()
                pedestal = origem.crop((0, 108, 207, 113)).getchannel("A").getbbox()
                # As pontas quase transparentes podem arredondar para alfa zero.
                assert abs(esquerda - pedestal[0]) <= 2 and abs(direita - pedestal[2]) <= 2
                assert 0 < apoio.getpixel((esquerda + 5, 6)) < apoio.getpixel((103, 6))
            assert imagens.setdefault(estilo, arte) == arte
            print(estilo, im.size, flush=True)
        assert len(set(imagens.values())) == 4
        conferir_entrada(jogo, base)
        print("Entrada conferida")
        executar(args.pacote, "desfazer")
        for nome in (*P.PACOTES, "../config.ini"):
            assert E.sha_arquivo(jogo / nome) == E.sha_arquivo(servidor / nome), nome
    print("TUDO CERTO")


if __name__ == "__main__":
    main()
