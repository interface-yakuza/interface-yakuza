"""Verificação do espaço de campos e ações após empacotar a camada 2."""
import os
import unittest
from xml.etree import ElementTree as ET

import tema_yakuza as tema
from pck import Pck


class Paineis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pacote = Pck(os.path.join(tema.SAIDA, "interfaces.pck"))
        cls.addClassCleanup(cls.pacote.close)

    def painel(self, nome):
        xml = self.pacote.read_name(f"interfaces\\{nome}.xml")
        janela = ET.fromstring(tema.decodificar_xml(xml)[0])
        return int(janela.get("Width")), {c.get("Name"): c for c in janela}

    def test_aprendizado_no_npc(self):
        largura, c = self.painel("teach")
        self.assertEqual(c["背景"].find("Resource/FrameImage").get("FileName"), r"tc126\builds\fundo.tga")
        for nome, campo in c.items():
            if nome and nome.startswith(("Txt_Skill", "Txt_Cost", "Txt_RestSP")):
                self.assertGreaterEqual(int(campo.get("Height")), 24, nome)
        for i in range(1, 9):
            topo = int(c[f"Txt_SkillName{i}"].get("y"))
            custo = int(c[f"Txt_CostMoney{i}"].get("y"))
            proximo = c[f"Txt_SkillName{i+1}"] if i < 8 else c["Control_6981450"]
            self.assertGreaterEqual(custo, topo + 24)
            self.assertGreaterEqual(int(proximo.get("y")), custo + 24)
        titulo = c["Control_388484460"]
        self.assertEqual(titulo.get("Align"), "1")
        self.assertEqual(2 * int(titulo.get("x")) + int(titulo.get("Width")), largura)
        self.assertEqual(c["Chk_Skilltree"].get("Command"), "skilltree")
        self.assertEqual(c["Btn_Back"].get("Command"), "movel")
        self.assertEqual(c["Btn_Foward"].get("Command"), "mover")
        prata = [v for v in c.values() if v.find("Text[@String='Prata']") is not None]
        self.assertEqual(len(prata), 8)
        for i, moeda in enumerate(sorted(prata, key=lambda v: int(v.get("y"))), 1):
            for linha in ((c[f"Txt_SkillName{i}"], c[f"Lbl_{i}b"], c[f"Txt_SkillLevel{i}"]),
                          (c[f"Lbl_{i}a"], c[f"Txt_CostSP{i}"], moeda, c[f"Txt_CostMoney{i}"])):
                fim = int(c[f"Skill_{i}"].get("x")) + 32
                for campo in linha:
                    self.assertGreater(int(campo.get("x")), fim)
                    fim = int(campo.get("x")) + int(campo.get("Width"))
                self.assertLess(fim, largura)

    def test_faixa_negociar(self):
        largura, c = self.painel("trade")
        faixa = c["Img_Title"]
        self.assertEqual(2 * int(faixa.get("x")) + int(faixa.get("Width")), largura)
        self.assertLessEqual(int(faixa.get("y")) + int(faixa.get("Height")), int(c["Txt_Name"].get("y")))
        self.assertEqual(c["Btn_Disclaimer"].get("Command"), "disclaimer")
        self.assertEqual(c["Btn_Disclaimer"].find("Text").get("FontSize"), "16")
        self.assertLess(int(c["Lab_01"].get("x")), 0)

    def test_nivel_da_forja(self):
        largura, controles = self.painel("produce_icon")
        fim = 0
        for nome in ("Control_137285496", "Txt_CurrentSkillName", "Control_196193439",
                     "Txt_CurrentSkillLevel", "Prgs_Level"):
            campo = controles[nome]
            x = int(campo.get("x"))
            self.assertGreaterEqual(x, fim + 4, nome)
            fim = x + int(campo.get("Width"))
            self.assertLessEqual(fim, largura - 20, nome)
        barra = controles["Prgs_Level"]
        self.assertLess(int(barra.get("y")) + int(barra.get("Height")), int(controles["Btn_Set1"].get("y")))

    def test_acoes_centralizadas(self):
        for nome, confirmar, cancelar in (
            ("skilledit", "Btn_Confirm", "Btn_Cancel"),
            ("inputstring3", "Btn_Decide", "Btn_Exit"),
            ("goldpwdchange", "Btn_Decide", "Btn_Exit"),
            ("enchase", "Btn_Enchase", "Btn_Cancel"),
            ("disenchase", "Btn_disEnchase", "Btn_Cancel"),
            ("produce_icon", "Btn_Produce", "Btn_Cancel"),
        ):
            with self.subTest(nome):
                largura, controles = self.painel(nome)
                a, b = controles[confirmar], controles[cancelar]
                self.assertEqual(a.get("y"), b.get("y"))
                self.assertEqual(a.get("Width"), b.get("Width"))
                self.assertGreaterEqual(int(b.get("Width")), 70)
                self.assertLess(int(a.get("x")) + int(a.get("Width")), int(b.get("x")))
                margem = largura - int(b.get("x")) - int(b.get("Width"))
                self.assertLessEqual(abs(margem - int(a.get("x"))), 1)

    def test_faixas_e_titulos(self):
        for nome in ("skilledit", "inputstring3", "storage3", "produce_icon", "enchase", "disenchase"):
            with self.subTest(nome=nome):
                largura, controles = self.painel(nome)
                titulo = controles["Lbl_Title"]
                self.assertEqual(titulo.get("Align"), "1")
                # centro da faixa, que em alguns painéis fica até 3 px fora do centro da janela
                self.assertLessEqual(abs(2 * int(titulo.get("x")) + int(titulo.get("Width")) - largura), 6)
                self.assertIsNone(titulo.find("Text").get("Color"))
                self.assertEqual(titulo.find("Text").get("TextLowerColor"), "244,194,114,0")

    def test_abas_de_fabricacao(self):
        largura, controles = self.painel("produce_icon")
        for linha in (1, 5):
            fim = 0
            for i in range(linha, linha + 4):
                aba = controles[f"Btn_Set{i}"]
                self.assertGreaterEqual(int(aba.get("x")), fim)
                fim = int(aba.get("x")) + int(aba.get("Width"))
                self.assertLessEqual(fim, largura)
                self.assertLessEqual(int(aba.get("y")) + int(aba.get("Height")),
                                     int(controles["Img_U01"].get("y")))
                if i < 3:
                    self.assertGreaterEqual(int(aba.get("Width")), 100)

    def test_campos_de_senha(self):
        for nome, campos in (
            ("inputstring3", ("DEFAULT_Txt_Input", "Txt_New", "Txt_NewConfirm")),
            ("goldpwdchange", ("DEFAULT_Txt_Input", "Txt_PwdConfirm")),
        ):
            with self.subTest(nome):
                largura, controles = self.painel(nome)
                fim = 36
                for campo in campos:
                    c = controles[campo]
                    self.assertGreater(int(c.get("y")), fim)
                    self.assertLess(int(c.get("x")) + int(c.get("Width")), largura)
                    self.assertEqual(c.get("Password"), "true")
                    fim = int(c.get("y")) + int(c.get("Height"))
                self.assertLess(fim, int(controles["Btn_Decide"].get("y")))


if __name__ == "__main__":
    unittest.main()
