"""Testes de integração da camada 2. Rodar depois de empacotar."""
import os
import unittest
from xml.etree import ElementTree as ET

import botoes_entrada
import tema_yakuza as tema
from pck import Pck


class Janelas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inter = Pck(os.path.join(tema.SAIDA, "interfaces.pck"))
        cls.addClassCleanup(cls.inter.close)
        cls.surf = Pck(os.path.join(tema.SAIDA, "surfaces.pck"))
        cls.addClassCleanup(cls.surf.close)

    def janela(self, nome):
        dados = self.inter.read_name(f"interfaces\\{nome}.xml")
        raiz = ET.fromstring(tema.decodificar_xml(dados)[0])
        return {c.get("Name"): c for c in raiz}

    def test_login(self):
        j = self.janela("login")
        self.assertEqual(j["Txt_PassWord"].get("Password"), "true")
        for nome in ("Txt_PassWord", "DEFAULT_Txt_Account", "Btn_Game"):
            self.assertEqual(j[nome].get("Command"), "confirm")
        self.assertEqual(j["Lbl_Server"].get("Command"), "changeserver")
        self.assertEqual(j["Btn_Quit"].get("Command"), "IDCANCEL")
        self.assertLessEqual(int(j["Txt_1"].get("x")) + int(j["Txt_1"].get("Width")),
                             int(j["Btn_Game"].get("x")))
        # login e seleção de personagem: botões próprios (botoes_entrada.py); lista de servidores: o botão padrão
        for janela, nomes in botoes_entrada.JANELAS.items():
            controles = self.janela(janela)
            for nome in nomes:
                for tag, estado in botoes_entrada.ESTADOS.items():
                    imagem = controles[nome].find("Resource/" + tag).get("FileName")
                    self.assertTrue(imagem.startswith("0zig\\entrada\\") and imagem.endswith(f"_{estado}.tga"),
                                    (janela, nome, tag, imagem))
                    self.assertIsNotNone(self.surf.find("surfaces\\" + imagem))
        servidores = self.janela("loginserverlist")
        for nome in ("Btn_Choose", "Btn_Exit"):
            for estado in ("FrameUpImage", "FrameDownImage"):
                imagem = servidores[nome].find("Resource/" + estado).get("FileName")
                self.assertEqual(imagem, tema.TEMA["personalizacoes"]["botao_padrao"])
                self.assertIsNotNone(self.surf.find("surfaces\\" + imagem))

    def test_filas_sem_russo(self):
        for janela in ("loginqueuenormal", "loginqueuevip"):
            for nome, controle in self.janela(janela).items():
                for texto in controle.findall("Text"):
                    self.assertNotRegex(texto.get("String", ""), "[\u0400-\u04ff]", f"{janela}.{nome}")

    def test_selecao(self):
        lista = self.janela("select")
        self.assertIn("Btn_Create", self.janela("manage"))
        painel = self.janela("manage2")
        for nome in ("Btn_Delete", "Btn_Restore", "Btn_Modify"):
            self.assertGreaterEqual(int(painel[nome].get("Width")), 80)
            self.assertNotIn(nome, lista)
        self.assertNotIn("Btn_Create", lista)
        fim = int(lista["Img_Title"].get("y")) + int(lista["Img_Title"].get("Height"))
        for i in range(1, 9):
            linha = lista[f"Rdo_Char{i}"]
            self.assertEqual(linha.get("Command"), f"char{i}")
            self.assertGreaterEqual(int(linha.get("y")), fim)
            fim = int(linha.get("y")) + int(linha.get("Height"))
        self.assertLessEqual(fim, int(lista["Control_236109640"].get("Height")))

    def test_chat(self):
        j = self.janela("chat")
        self.assertNotIn("Btn_JoinChannel", j)
        self.assertIn("Btn_JoinChannel1", j)
        fim = None
        for i in (1, 2, 3, 4, 6, 7):
            b = j[f"Btn_Set{i}"]
            self.assertEqual(b.get("Command"), f"set{i}")
            x = int(b.get("x"))
            if fim is not None:
                self.assertEqual(x, fim + 1)
            fim = x + int(b.get("Width"))
        self.assertLessEqual(fim, 268)  # ícones do cliente
        for nome in ("Btn_Set6", "Btn_Set7"):
            b = j[nome]
            self.assertEqual(b.get("TextOffsetY"), "0")
            self.assertEqual(b.get("y"), j["Btn_Set4"].get("y"))
            imagens = {b.find("Resource/" + tag).get("FileName")
                       for tag in ("FrameUpImage", "FrameDownImage", "FrameOnHoverImage")}
            self.assertEqual(len(imagens), 3)
            for im in imagens:
                self.assertIsNotNone(self.surf.find("surfaces\\" + im))

    def test_configuracao(self):
        j = self.janela("setting_game")
        for id_, rotulo in [(3, "lb_队伍频道"), (16, "lb_aliance_chat")]:
            c = j[f"Ch_{id_}"]
            self.assertEqual(c.get("Command"), f"ch{id_}")
            self.assertIsNotNone(c.find("Resource/CheckedImage"))
            self.assertEqual(c.get("y"), j[rotulo].get("y"))
        self.assertGreaterEqual(int(j["Ch_16"].get("y")), int(j["Ch_3"].get("y")) + 18)
        for nome in ("Ch_TC126AvisoRaro", "Chk_ShowMsgTime"):
            y = int(j[nome].get("y"))
            self.assertGreaterEqual(y, int(j["Txt_Reply"].get("y")) + int(j["Txt_Reply"].get("Height")))
            self.assertLessEqual(y + 18, 435)  # abaixo ficam os controles criados pelo cliente
        for aba in ("game", "quickkey", "system", "video"):
            titulo = self.janela("setting_" + aba)["title"]
            self.assertEqual(titulo.get("Align"), "1")
            self.assertEqual(2 * int(titulo.get("x")) + int(titulo.get("Width")), 322)

    def test_busca_e_mascotes(self):
        j = self.janela("quest")
        busca = j["Edt_TC126Busca"]
        self.assertLessEqual(int(busca.get("y")) + int(busca.get("Height")), int(j["Tv_Quest"].get("y")))
        j = self.janela("petlist")
        for i in range(1, 11):
            self.assertGreaterEqual(int(j[f"Img_Icon{i}"].get("x")) - int(j[f"Txt_Level{i}"].get("x")), 52)

    def test_titulos(self):
        protecao = self.janela("inputstring10")["Lbl_Title"]
        self.assertEqual(protecao.find("Text").get("String"), "Proteção")
        self.assertEqual(protecao.get("Align"), "1")
        cofre = self.janela("inputstring")
        self.assertLess(int(cofre["Control_285650307"].get("x")), -900)
        self.assertEqual(cofre["Control_49354896"].find("Text").get("String"), "Digite o código do cofre")
        self.assertEqual(cofre["Lbl_Title"].get("Align"), "1")
        equipe = self.janela("arrangeteamsip")
        self.assertEqual(equipe["Lbl_Title"].get("y"), "6")
        self.assertEqual([equipe["Btn_Confirm"].get(k) for k in ("x", "y")], ["190", "330"])
        for n in ("inputstring5", "inputstring10"):
            j = self.janela(n)
            self.assertLess(int(j["Control_285650307"].get("x")), -900)
            self.assertEqual(j["Lbl_Title"].find("Text").get("FontSize"), "16")
        for n, nome in (("qshop", "titletxt"), ("activity", "Lab_Title"), ("arrangeteamsip", "Lbl_Title"),
                        ("action", "Lab_01"), ("shop", "Txt_Vendor"), ("auctionbuylist", "title")):
            with self.subTest(janela=n):
                titulo = self.janela(n)[nome]
                self.assertEqual(titulo.get("Align"), "1")
                marca = titulo.find("Text")
                self.assertIsNone(marca.get("Color"))
                self.assertEqual(marca.get("TextLowerColor"), "244,194,114,0")

    def test_dica_do_servidor(self):
        recurso = self.janela("tmpl_hint")[None].find("FrameImage").get("FileName")
        with Pck(os.path.join(tema.caminho("elements_oficial"), "surfaces.pck")) as servidor:
            original = servidor.read_name(r"surfaces\window\对话框_标准边框.dds")
        antes = tema.abrir_imagem(original).convert("RGBA")
        depois = tema.abrir_imagem(self.surf.read_name("surfaces\\" + recurso)).convert("RGBA")
        self.assertEqual(antes.size, depois.size)
        self.assertEqual(antes.getchannel("A").tobytes(), depois.getchannel("A").tobytes())
        centro = (8, 8, antes.width - 8, antes.height - 8)
        self.assertEqual(antes.crop(centro).tobytes(), depois.crop(centro).tobytes())
        self.assertNotEqual(antes.tobytes(), depois.tobytes())
        for y in range(antes.height):
            for x in range(antes.width):
                r, g, b, _ = depois.getpixel((x, y))
                if antes.getpixel((x, y)) != depois.getpixel((x, y)):
                    self.assertGreater(r, max(g, b))
                    self.assertEqual(r, round(0.6 * max(antes.getpixel((x, y))[:3])))

    def test_fundos_e_prompt(self):
        recurso = self.janela("arrangeteamsip")[None].find("FrameImage").get("FileName")
        im = tema.abrir_imagem(self.surf.read_name("surfaces\\" + recurso)).convert("RGBA")
        self.assertGreaterEqual(im.getpixel((im.width // 2, im.height // 2))[3], 210)
        padrao = self.janela("character")["Btn_TitleList"].find("Resource/FrameUpImage").get("FileName")
        for n, nome in (("tmpl_msgbox", "Btn_Tmpl"), ("messagebox", "Btn_Yes"), ("quickaction", "Follow")):
            self.assertEqual(self.janela(n)[nome].find("Resource/FrameUpImage").get("FileName"), padrao)


if __name__ == "__main__":
    unittest.main()
