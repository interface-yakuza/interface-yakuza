"""Conferência dos recursos usados pelo cliente para criar as confirmações."""
import os
import unittest
from xml.etree import ElementTree as ET

import tema_yakuza as tema
from prompt_grupo import HOVER, HOVER_CLIENTE, ROTULOS
from pck import Pck


def conferir(inter, surf):
    def janela(nome):
        return ET.fromstring(tema.decodificar_xml(inter.read_name(f"interfaces\\{nome}.xml"))[0])

    prompt = janela("tmpl_msgbox")
    fundo = prompt.find("Resource/FrameImage").get("FileName")
    assert fundo == janela("tmpl_hint").find("Resource/FrameImage").get("FileName")
    explicito = janela("messagebox")
    assert explicito.find("Resource/FrameImage").get("FileName") == fundo
    for nome in ("Btn_Yes", "Btn_No"):
        recurso = explicito.find(f"./STILLIMAGEBUTTON[@Name='{nome}']/Resource")
        for tag in ("FrameUpImage", "FrameDownImage", "FrameOnHoverImage"):
            caminho = recurso.find(tag).get("FileName")
            esperado = HOVER if tag == "FrameOnHoverImage" else tema.TEMA["personalizacoes"]["botao_padrao"]
            assert caminho == esperado
    assert surf.find("surfaces\\" + fundo) is not None
    botao = prompt.find("./STILLIMAGEBUTTON[@Name='Btn_Tmpl']")
    assert botao.get("Command") == "IDCANCEL"
    assert botao.find("Text").get("Color") == "255,255,255,255"
    recursos = botao.find("Resource")
    assert recursos.find("FrameOnHoverImage").get("FileName") == HOVER
    for tag in ("FrameUpImage", "FrameDownImage", "FrameOnHoverImage"):
        nome = recursos.find(tag).get("FileName")
        imagem = tema.abrir_imagem(surf.read_name("surfaces\\" + nome)).convert("RGBA")
        assert imagem.getpixel((imagem.width // 2, imagem.height // 2))[3] > 0, nome
    texto = tema.decodificar_xml(inter.read_name(r"interfaces\msgbox.stf"))[0]
    rotulos = dict(linha.split(maxsplit=1) for linha in texto.splitlines() if linha.strip())
    for indice, rotulo in ROTULOS.items():
        assert rotulos[str(indice)] == f'"{rotulo}"'


class Prompt(unittest.TestCase):
    def test_realce_do_cliente(self):
        with Pck(os.path.join(tema.SAIDA, "surfaces.pck")) as surf:
            dados = surf.read_name(HOVER_CLIENTE)
            self.assertEqual(dados, surf.read_name("surfaces\\" + HOVER))
            im = tema.abrir_imagem(dados).convert("RGBA")
            centro = im.crop((im.width // 4, im.height // 4, 3 * im.width // 4, 3 * im.height // 4))
            self.assertGreaterEqual(centro.getchannel("A").getextrema()[0], 128)

    def test_modelo_de_confirmacao(self):
        with Pck(os.path.join(tema.SAIDA, "interfaces.pck")) as inter, \
                Pck(os.path.join(tema.SAIDA, "surfaces.pck")) as surf:
            conferir(inter, surf)



if __name__ == "__main__":
    unittest.main()
