"""Verificação do espaço de campos e ações após empacotar a camada 2."""
import os
import re
import unittest
from xml.etree import ElementTree as ET

import tema_yakuza as tema
import titulos
import transplante as tp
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

    def sem_sobreposicao(self, controles, criados, largura, altura):
        """criados: retângulos dos botões que o programa do jogo cria. Nenhum botão ou campo pode se cruzar nem sair da janela."""
        r = lambda c: tuple(int(c.get(k)) for k in ("x", "y", "Width", "Height"))  # noqa: E731
        caixas = {n: r(controles[n]) for n in controles if n and n.startswith(("Btn_", "Txt_Message", "Edi_Bg2", "Txt_Name", "Txt_GroupMsg"))
                  and not n.startswith(("Btn_Sort", "Btn_Refresh", "Btn_Close")) and int(controles[n].get("x") or 0) >= 0
                  and int(controles[n].get("Width") or 0) > 0}
        caixas.update(criados)
        for a, (x, y, w, h) in caixas.items():
            self.assertTrue(x >= 0 and x + w <= largura and y >= 0 and y + h <= altura, a)
            for b, (x2, y2, w2, h2) in caixas.items():
                if a < b and {a, b} != {"Edi_Bg2", "Txt_Message"}:
                    self.assertFalse(x < x2 + w2 and x2 < x + w and y + 1 < y2 + h2 and y2 + 1 < y + h, (a, b))

    def test_botoes_criados_pelo_jogo(self):
        """Mapa de treino e Desafiar clã saem de Btn_FindPlayer (e da altura de Diplomacia); Remontar, de Btn_Disband."""
        n = lambda c, k: int(c.get(k))  # noqa: E731
        largura, c = self.painel("guildmanage")
        buscar, dipl = c["Btn_FindPlayer"], c["Btn_Diplomacy"]
        self.assertEqual((n(buscar, "x"), n(buscar, "Width")), (n(dipl, "x"), n(dipl, "Width")))
        x, h = n(buscar, "x") - 91, n(buscar, "Height")
        self.assertLessEqual(n(c["Txt_Message"], "x") + n(c["Txt_Message"], "Width") + 4, x)
        self.sem_sobreposicao(c, {"treino": (x, n(dipl, "y"), 84, h), "desafio": (x, n(buscar, "y"), 84, h)}, largura - 28, 440)
        self.assertEqual([c[k].find("Text").get("String") for k in ("Btn_GuildKick", "Btn_GuildQuit")], ["Expulsar", "Sair do Clã"])
        largura, c = self.painel("arrangeteamsip")
        x, y, h = n(c["Btn_Disband"], "x") - 65, n(c["Btn_Disband"], "y"), n(c["Btn_Disband"], "Height")
        self.sem_sobreposicao({k: v for k, v in c.items() if k != "Edi_Bg2"}, {"remontar": (x, y, 62, h)}, largura, 450)
        self.assertEqual((n(c["Btn_Invite"], "x"), n(c["Btn_Invite"], "Width")), (x, 62))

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

    def test_cabecalhos_do_servidor_trocados(self):
        """As 46 janelas: faixa vermelha dentro da janela, título em português e nada clicável embaixo dele."""
        for janela, (rotulo, _origem, _pt) in titulos.CABECALHOS.items():
            with self.subTest(janela):
                texto = tema.decodificar_xml(self.pacote.read_name(f"interfaces\\{janela}.xml"))[0]
                largura = int(re.search(r'<DIALOG\b[^>]*?\sWidth="(\d+)"', texto)[1])
                self.assertNotIn("version02\\标题\\", texto)
                faixa = next(m[0] for m in titulos.FIGURA.finditer(texto) if titulos.FAIXA_PERSONAGEM in m[0])
                at = tp._abertura(faixa)[1]
                self.assertGreaterEqual(int(at["x"]), 0)
                self.assertLessEqual(int(at["x"]) + int(at["Width"]), largura)
                titulo = re.search(rf'<LABEL Name="{re.escape(rotulo)}"[^>]*>.*?</LABEL>', texto, re.S)[0]
                self.assertNotRegex(re.search(r'String="([^"]*)"', titulo)[1], "[А-я一-龥]|Unique")
                x, y, w = (int(tp._abertura(titulo)[1][k]) for k in ("x", "y", "Width"))
                for m in re.finditer(r"<(STILLIMAGEBUTTON|CHECK|RADIO|COMBO)\s[^>]*>", texto):
                    c = tp._abertura(m[0])[1]
                    if tp.escondido(c):
                        continue
                    try:
                        a, b, lc, ac = (int(c.get(k, 0)) for k in ("x", "y", "Width", "Height"))
                    except ValueError:
                        continue
                    self.assertFalse(a < x + w and x < a + lc and b < y + 20 and y < b + ac,
                                     f"título sobre {c.get('Name')}")

    def test_botao_remontar_cabe_no_grupo(self):
        """O cliente cria o botão "Remontar grupo" (23 px) 20 px depois do ícone mais à direita do cabeçalho e ignora o
        mouse fora do retângulo da janela."""
        texto = tema.decodificar_xml(self.pacote.read_name("interfaces\\teammain.xml"))[0]
        def campo(nome, atributo):
            return int(re.search(rf'<\w+ Name="{nome}"[^>]*?\s{atributo}="(-?\d+)"', texto)[1])
        fim = max(campo(n, "x") for n in ("Chk_Mini", "Btn_Arrow", "Chk_Buff")) + 20 + 23
        self.assertLessEqual(fim, campo("Win_TeamMain", "Width"))
        self.assertEqual(campo("Edit_01", "Width"), 170)

    def test_icones_do_servidor_ao_lado_dos_botoes(self):
        """O cliente cria os ícones de bônus de PvP e de Equilíbrio à direita da fileira de botões do personagem, com a
        altura do último botão, mas só considera botões com y de 0 a 4. Fora disso, põe a espada embaixo do retrato."""
        texto = tema.decodificar_xml(self.pacote.read_name("interfaces\\hpmpxp.xml"))[0]
        def caixa(nome):
            at = tp._abertura(re.search(rf'<\w+ Name="{nome}"[^>]*>', texto)[0])[1]
            return tuple(int(at.get(k, 0)) for k in ("x", "y", "Width", "Height"))
        botoes = [caixa(n) for n in ("Chk_AutoLock", "Chk_SwitchSafety", "Chk_Sight", "Chk_Player", "Chk_Surround",
                                     "Btn_Setting")]
        for x, y, _w, _h in botoes:
            self.assertGreaterEqual(x, 0)
            self.assertIn(y, range(0, 5))
        x, y, w, h = max(botoes, key=lambda b: b[0] + b[2])
        fim = x + w + 1 + 2 * (h + 1)  # os dois ícones
        self.assertLessEqual(fim, caixa("Win_Hpmpxp")[2])
        self.assertLess(y + h, caixa("Prgs_HP")[1])

    def test_daimon_no_lugar_de_genie(self):
        for janela in ("tc126_builds_janela", "elf_retrain", "elf_topill"):
            with self.subTest(janela):
                texto = tema.decodificar_xml(self.pacote.read_name(f"interfaces\\{janela}.xml"))[0]
                textos = " ".join(re.findall(r'String="([^"]*)"', texto))
                self.assertIn("Daimon", textos)
                self.assertNotRegex(textos, "(?i)genie|gênio")

    def test_lingueta_da_porcentagem(self):
        """A porcentagem de experiência fica dentro da lingueta, ao lado da bola do nível, com letra menor que a dele."""
        texto = tema.decodificar_xml(self.pacote.read_name("interfaces\\hpmpxp.xml"))[0]
        def controle(nome):
            bloco = re.search(rf'<(\w+) Name="{nome}".*?</\1>', texto, re.S)[0]
            return bloco, tp._abertura(re.match(r"<[^>]*>", bloco)[0])[1]
        lingueta, at = controle("Back2")
        self.assertIn("0ZiG\\tg\\nivel_exp.tga", lingueta)
        x, y, w, h = (int(at[k]) for k in ("x", "y", "Width", "Height"))
        with Pck(os.path.join(tema.SAIDA, "surfaces.pck")) as s:
            im = tema.abrir_imagem(s.read_name("surfaces\\0zig\\tg\\nivel_exp.tga")).convert("RGBA")
        self.assertEqual(im.size, (w, h))
        self.assertEqual(im.getpixel((0, h // 2))[3], 0)  # vazado onde fica a bola do nível
        self.assertEqual(im.getpixel((w // 2, h // 2))[3], 255)
        exp, ate = controle("TXT_EXP")
        nivel = controle("TXT_LV")[0]
        # a bola do nível cobre os 7 px da esquerda e o corte inclinado, os 8 da direita; o texto tem uns 22 px
        self.assertTrue(x + 7 <= int(ate["x"]) - 11 and int(ate["x"]) + 11 <= x + w - 8, ate["x"])
        self.assertTrue(y <= int(ate["y"]) <= y + h - 9)
        tamanho = lambda b: int(re.search(r'FontSize="(\d+)"', b)[1])
        self.assertLess(tamanho(exp), tamanho(nivel))
        self.assertLess(texto.index('Name="Back1"'), texto.index('Name="Back2"'))
        self.assertLess(texto.index('Name="Back2"'), texto.index('Name="TXT_EXP"'))


if __name__ == "__main__":
    unittest.main()
