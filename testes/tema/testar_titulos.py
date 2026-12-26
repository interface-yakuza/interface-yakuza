"""Testes independentes dos PCKs para a passagem final de títulos."""
import unittest
from xml.etree import ElementTree as ET

import titulos


def janela(nome="Lbl_Title", outro="Control_227224809", faixa=titulos.FAIXA):
    return f'''<DIALOG Width="264" Height="200">
    <IMAGEPICTURE Name="Img_Title" x="4" y="6" Width="256" Height="30">
      <Resource><FrameImage FileName="{faixa}"/></Resource>
    </IMAGEPICTURE>
    <LABEL Name="{nome}" x="73" y="8"><Text String="Ação" FontSize="16" FadeColor="true"/></LABEL>
    <LABEL Name="{outro}" x="5" y="29"><Text String="Outro texto"/></LABEL>
    <LABEL Name="Valor" x="7" y="35"><Text String="Ação"/></LABEL>
    <STILLIMAGEBUTTON Name="Btn_Close" x="233" y="11" Width="20" Height="20" Command="IDCANCEL"/>
    </DIALOG>'''


class Titulos(unittest.TestCase):
    def test_atalho_builds_horizontal_preserva_original(self):
        xml = '''<DIALOG Width="277">
        <STILLIMAGEBUTTON Name="Btn_Function"><Resource></Resource></STILLIMAGEBUTTON>
        <STILLIMAGEBUTTON Name="Btn_ModeChange"/>
        <CHECK Name="Chk_temp" Command="mini"/>
        <STILLIMAGEBUTTON Name="Btn_TC126Builds" x="-99997" y="-99997" Command="HelpName_Win_TC126Builds">
        <Hint String="Criador de Builds"/><Resource><FrameUpImage FileName="menu_h_normal.tga"/></Resource>
        </STILLIMAGEBUTTON></DIALOG>'''
        corrigir = titulos.ajustar_negociacao_e_barra
        novo = corrigir("winmain", xml)
        self.assertEqual(corrigir("winmain", novo), novo)
        barra = ET.fromstring(novo)
        original, atalho = barra[-2:]
        self.assertEqual(original.get("x"), "-99997")
        self.assertEqual(atalho.get("Name"), "Btn_YakuzaBuilds")
        self.assertEqual(atalho.get("Command"), original.get("Command"))
        self.assertEqual(atalho.find("Hint").get("String"), "Criador de Builds")
        self.assertEqual(atalho.find("Resource/FrameUpImage").get("FileName"), "menu_v_normal.tga")
        self.assertEqual(int(atalho.get("x")) + int(atalho.get("Width")), int(barra[0].get("x")))

    def test_negociar_mantem_acao_e_nome_do_jogador(self):
        xml = '''<DIALOG Width="325">
        <LABEL Name="Txt_Name" y="31"/>
        <STILLIMAGEBUTTON Name="Btn_Disclaimer" Command="disclaimer"><Text String="Negociar"/></STILLIMAGEBUTTON>
        <LABEL Name="Lab_01" x="16"><Text String="Trade"/></LABEL></DIALOG>'''
        corrigir = titulos.ajustar_negociacao_e_barra
        nome, botao, antigo = ET.fromstring(corrigir("trade", xml))
        self.assertEqual(nome.get("y"), "31")
        self.assertEqual(botao.get("Command"), "disclaimer")
        self.assertLess(int(antigo.get("x")), -1000)
        sem_acao = xml.replace("disclaimer", "outro")
        self.assertEqual(corrigir("trade", sem_acao), sem_acao)

    def test_barra_horizontal_tem_funcoes_e_rotacao(self):
        xml = '''<DIALOG Width="277">
        <STILLIMAGEBUTTON Name="Btn_Function" x="-999133"><Resource></Resource></STILLIMAGEBUTTON>
        <STILLIMAGEBUTTON Name="Btn_ModeChange" x="-9999" Width="16"/>
        <CHECK Name="Chk_temp" Command="mini"/></DIALOG>'''
        corrigir = titulos.ajustar_negociacao_e_barra
        self.assertEqual(corrigir("winmainb", xml), xml)
        novo = corrigir("winmain", xml)
        self.assertEqual(corrigir("winmain", novo), novo)
        barra = ET.fromstring(novo)
        funcoes, girar, recolher = barra
        self.assertEqual(len(funcoes.find("Resource")), 3)
        self.assertGreater(int(funcoes.get("x")), 0)
        self.assertGreaterEqual(int(girar.get("x")), 270)
        self.assertLessEqual(int(girar.get("x")) + 16, int(barra.get("Width")))
        self.assertEqual(recolher.get("Command"), "mini")

    def test_faixa_antes_do_titulo_sem_mover_botao(self):
        xml = r'''<DIALOG Width="500" Height="300">
        <LABEL Name="Txt_Name" y="12"><Text String="Молитва"/></LABEL>
        <IMAGEPICTURE Name="Img" Width="364" Height="62">
        <Resource><FrameImage FileName="version02\标题\势力标题栏.tga"/></Resource>
        </IMAGEPICTURE>
        <STILLIMAGEBUTTON Name="Fechar" Command="IDCANCEL"/>
        </DIALOG>'''
        self.assertEqual(titulos.ajustar_painel("login", xml), xml)
        novo = titulos.ajustar_painel("prayforincense", xml)
        self.assertEqual(novo, titulos.ajustar_painel("prayforincense", novo))
        faixa, titulo, fechar = ET.fromstring(novo)
        self.assertEqual(faixa.get("x"), "68")
        self.assertEqual(titulo.find("Text").get("String"), "Oração")
        self.assertEqual(fechar.get("Command"), "IDCANCEL")

    def test_missoes_sem_duplicar_faixa(self):
        linhas = ''.join(f'<LABEL Name="Lbl_Quest{i}" x="12"><Text String="Missão"/></LABEL>'
                         f'<STILLIMAGEBUTTON Name="Btn_Done{i}"><Text String="Confirm"/></STILLIMAGEBUTTON>'
                         for i in range(1, 10))
        xml = ('<DIALOG Width="220"><LABEL Name="Control_227224809"><Text String="Quest Info"/>'
               '</LABEL>' + linhas + '</DIALOG>')
        novo = titulos.ajustar_painel("questdone", xml)
        self.assertEqual(novo, titulos.ajustar_painel("questdone", novo))
        self.assertEqual(novo.count("Img_FaixaMissoes"), 1)
        self.assertEqual(novo.count('String="Confirmar"'), 9)
        self.assertEqual(novo.count('String="Missão"'), 9)

    def test_pares_conferidos(self):
        for menu, (principal, duplicata) in titulos.DUPLAS.items():
            with self.subTest(menu=menu):
                xml = janela(principal, duplicata)
                novo, info = titulos.corrigir(menu, xml)
                raiz = ET.fromstring(novo)
                self.assertEqual(info["ocultos"], [duplicata])
                self.assertEqual(raiz[2].get("x"), "-9999")
                self.assertEqual(raiz[1].get("Align"), "1")
                self.assertEqual(2 * int(raiz[1].get("x")) + int(raiz[1].get("Width")), 264)
                self.assertEqual(raiz[1].find("Text").get("FadeColor"), "false")
                self.assertEqual(raiz[3].get("x"), "7")
                self.assertEqual(raiz[4].get("Command"), "IDCANCEL")
                self.assertEqual(titulos.corrigir(menu, novo)[0], novo)

    def test_sem_duplicata_conhecida(self):
        xml = janela()
        novo, info = titulos.corrigir("storage3", xml)
        self.assertEqual(info["ocultos"], [])
        self.assertEqual(ET.fromstring(novo)[2].get("x"), "5")

    def test_protecoes(self):
        for nome, xml in [("login", janela()), ("tc126_exemplo", janela()),
                          ("outra", janela(faixa="titulo_com_texto.tga")),
                          ("outra", janela(outro="Lab_Title").replace('y="29"', 'y="7"')),
                          ("enchase", janela(nome="Desconhecido")),
                          ("enchase", janela().replace('x="73"', 'x="-9999"'))]:
            with self.subTest(nome=nome):
                self.assertEqual(titulos.corrigir(nome, xml)[0], xml)


class Padronizar(unittest.TestCase):
    def xml(self, faixa, altura, y_faixa=6, y_titulo=9, cor='Color="255,255,255,255"'):
        return f'''<DIALOG Width="264" Height="200">
    <IMAGEPICTURE Name="Img_Title" x="4" y="{y_faixa}" Width="256" Height="{altura}">
      <Resource><FrameImage FileName="{faixa}"/></Resource>
    </IMAGEPICTURE>
    <LABEL Name="Lbl_Title" x="30" y="{y_titulo}" Width="204" Height="22" Align="1"><Text String="Ação" FontSize="15" {cor}/></LABEL>
    </DIALOG>'''

    def test_criador_de_builds_usa_cor_explicita(self):
        xml = self.xml(titulos.FAIXA, 30).replace("Lbl_Title", "Lbl_Titulo")
        for sufixo in ("janela", "escolha", "confirma"):
            novo, _ = titulos.padronizar("tc126_builds_" + sufixo, xml)
            marca = ET.fromstring(novo)[1].find("Text")
            self.assertEqual(marca.get("Color"), "252,234,204,255")
            self.assertEqual(marca.get("FadeColor"), "false")
            self.assertEqual(marca.get("FontSize"), "14")

    def test_estilo_e_centro(self):
        novo, info = titulos.padronizar("qualquer", self.xml(titulos.FAIXA, 30))
        texto = ET.fromstring(novo)[1]
        marca = texto.find("Text")
        self.assertIsNone(marca.get("Color"))
        for k, v in titulos.ESTILO.items():
            self.assertEqual(marca.get(k), v)
        self.assertEqual(marca.get("FontSize"), "16")
        self.assertEqual(texto.get("y"), "6")
        self.assertEqual(info["y"], 6)
        self.assertEqual(titulos.padronizar("qualquer", novo)[0], novo)

    def test_faixa_grande_como_em_personagem(self):
        novo, _ = titulos.padronizar("character", self.xml(r"0ZiG\bag\titulo_b_vermelho_fosco.tga", 62, 0, 15))
        self.assertEqual(ET.fromstring(novo)[1].get("y"), "15")

    def test_centro_horizontal(self):
        sem_largura = self.xml(titulos.FAIXA, 30).replace(' Width="204" Height="22" Align="1"', "")
        titulo = ET.fromstring(titulos.padronizar("qualquer", sem_largura)[0])[1]
        self.assertEqual([titulo.get(k) for k in ("x", "Width", "Align")], ["4", "256", "1"])
        descentrado = self.xml(titulos.FAIXA, 30).replace('x="30" y="9"', 'x="60" y="9"')
        titulo = ET.fromstring(titulos.padronizar("qualquer", descentrado)[0])[1]
        self.assertEqual([titulo.get(k) for k in ("x", "Width")], ["4", "256"])
        certo = ET.fromstring(titulos.padronizar("qualquer", self.xml(titulos.FAIXA, 30))[0])[1]
        self.assertEqual([certo.get(k) for k in ("x", "Width")], ["30", "204"])

    def test_faixa_fora_do_centro_mantem_o_x(self):
        xml = self.xml(titulos.FAIXA, 30).replace('Width="264"', 'Width="400"', 1)
        titulo = ET.fromstring(titulos.padronizar("qualquer", xml)[0])[1]
        self.assertEqual((titulo.get("x"), titulo.get("Width")), ("30", "204"))
        sem_largura = xml.replace(' Width="204" Height="22" Align="1"', "")
        titulo = ET.fromstring(titulos.padronizar("qualquer", sem_largura)[0])[1]
        self.assertEqual((titulo.get("x"), titulo.get("Width")), ("4", "256"))

    def test_menu_novo_sem_faixa_e_fonte_do_cliente(self):
        xml = ('<DIALOG Width="560" Height="404"><LABEL Name="Lbl_Titulo" x="0" y="4" Width="560" Height="22" Align="1">'
               '<Text String="Casa" FontName="AAA" FontSize="14" Color="255,203,74,255"/></LABEL></DIALOG>')
        novo, info = titulos.padronizar("tc126_exemplo", xml, {"AAA": "BBB"})
        marca = ET.fromstring(novo)[0].find("Text")
        self.assertEqual((marca.get("FontName"), marca.get("FontSize"), marca.get("Color")), ("BBB", "14", None))
        self.assertEqual(ET.fromstring(novo)[0].get("y"), "4")
        self.assertEqual(titulos.padronizar("outra", xml)[0], xml)

    def test_sem_faixa_conhecida_nao_muda(self):
        xml = self.xml("outra.tga", 30)
        self.assertEqual(titulos.padronizar("qualquer", xml), (xml, {}))



class Cabecalhos(unittest.TestCase):
    """Janelas de CABECALHOS: faixa original do servidor trocada pela vermelha, título em português."""

    def xml(self, janela, texto=None, faixa="标题栏（长）.tga", largura=649, moldura=(4, 639), antes=False, y=0, resto=""):
        rotulo, origem, _pt = titulos.CABECALHOS[janela]
        titulo = (f'<LABEL Name="{rotulo}" x="30" y="9"><Text String="{texto or origem or "Negociar GOLD"}" '
                  'FontName="AAA" FontSize="13" Color="1,2,3,4"/></LABEL>')
        banda = (f'<IMAGEPICTURE Name="Img_Title" x="84" y="{y}" Width="565" Height="67"><Resource>'
                 f'<FrameImage FileName="version02\\标题\\{faixa}" Frames="0"/></Resource></IMAGEPICTURE>')
        return (f'<DIALOG Name="Win" Width="{largura}" Height="400"><EDIT Name="Edi_Bg" x="{moldura[0]}" y="16" '
                f'Width="{moldura[1]}" Height="380"><Resource><FrameImage FileName="0ZiG\\bag\\通用一级底框.tga"/>'
                f'</Resource></EDIT>{titulo + banda if antes else banda + titulo}'
                f'<STILLIMAGEBUTTON Name="Btn_Close" x="612" y="26" Command="IDCANCEL"/>{resto}</DIALOG>')

    def partes(self, janela, xml):
        novo, _ = titulos.ajustar_cabecalho(janela, xml)
        self.assertEqual(titulos.ajustar_cabecalho(janela, novo)[0], novo)  # aplicar de novo não muda nada
        raiz = ET.fromstring(novo)
        filhos = list(raiz)
        faixa = next(f for f in filhos if f.get("Name") == "Img_Title")
        titulo = next(f for f in filhos if f.get("Name") == titulos.CABECALHOS[janela][0])
        self.assertLess(filhos.index(faixa), filhos.index(titulo))
        self.assertEqual(faixa.find("Resource/FrameImage").get("FileName"), titulos.FAIXA_PERSONAGEM)
        return faixa, titulo, raiz

    def test_lista(self):
        self.assertEqual(len(titulos.CABECALHOS), 46)
        self.assertFalse(titulos.CABECALHOS.keys() & titulos.PAINEIS_METALICOS)
        self.assertEqual(sum(1 for _r, o, _p in titulos.CABECALHOS.values() if o), 42)

    def test_cada_faixa_de_origem(self):
        self.assertEqual(len(titulos.FAIXAS_ORIGINAIS), 6)
        for arquivo, desce in titulos.FAIXAS_ORIGINAIS.items():
            with self.subTest(arquivo):
                faixa, titulo, raiz = self.partes("goldtrade", self.xml("goldtrade", faixa=arquivo.rsplit("\\", 1)[1]))
                self.assertEqual([faixa.get(k) for k in ("x", "y", "Width", "Height")], ["141", str(desce), "364", "62"])
                self.assertEqual(titulo.get("y"), str(15 + desce))
                self.assertEqual(titulo.find("Text").get("String"), "Negociar GOLD")
                self.assertIsNone(titulo.find("Text").get("Color"))
                self.assertEqual(raiz.find("STILLIMAGEBUTTON").attrib,
                                 dict(Name="Btn_Close", x="612", y="26", Command="IDCANCEL"))

    def test_janela_estreita_e_moldura_fora_do_centro(self):
        for largura, moldura in ((320, (0, 319)), (400, (0, 355)), (310, (0, 336)), (289, (0, 289))):
            with self.subTest(largura):
                faixa, titulo, _ = self.partes("fireworks", self.xml("fireworks", largura=largura, moldura=moldura))
                x, w = int(faixa.get("x")), int(faixa.get("Width"))
                self.assertGreaterEqual(x, 0)
                self.assertLessEqual(x + w, largura)
                self.assertLessEqual(abs(2 * x + w - (2 * moldura[0] + moldura[1])), 1)
                self.assertEqual(int(titulo.get("x")), x + titulos.MARGEM_CABECALHO)

    def test_titulo_antes_da_faixa(self):
        self.partes("elf_xidian", self.xml("elf_xidian", antes=True))

    def test_xml_desbalanceado_do_servidor(self):
        xml = self.xml("aircraft", resto="<Resource>")
        novo, _ = titulos.ajustar_cabecalho("aircraft", xml)
        self.assertIn('String="Aceleração"', novo)
        self.assertTrue(novo.endswith("<Resource></DIALOG>"))

    def test_traducao_por_janela(self):
        for janela, (_rotulo, origem, portugues) in titulos.CABECALHOS.items():
            if origem:
                with self.subTest(janela):
                    texto = self.partes(janela, self.xml(janela))[1].find("Text").get("String")
                    self.assertEqual(texto, portugues)
        self.assertEqual(titulos.CABECALHOS["wedding"][1:], ("Регистрация", "Registro de casamento"))
        self.assertEqual(titulos.TITULOS_PT["Регистрация"], "Inscrição")

    def test_titulo_novo_do_servidor_fica(self):
        _faixa, titulo, _ = self.partes("wedding", self.xml("wedding", texto="Новый текст"))
        self.assertEqual(titulo.find("Text").get("String"), "Новый текст")

    def test_fonte_do_cliente(self):
        novo, _ = titulos.ajustar_cabecalho("goldtrade", self.xml("goldtrade"), {"AAA": "BBB"})
        self.assertIn('FontName="BBB"', novo)

    def test_para_com_o_nome_da_janela(self):
        certo = self.xml("goldtrade")
        for ruim in (certo.replace("标题栏（长）", "outra"), certo.replace('Name="Title"', 'Name="Outro"'),
                     certo.replace("<STILL", certo[certo.index("<IMAGEP"):certo.index("<LABEL")] + "<STILL", 1)):
            with self.assertRaisesRegex(titulos.ErroCabecalho, "goldtrade"):
                titulos.ajustar_cabecalho("goldtrade", ruim)

    def test_para_se_faltar_janela_no_pacote(self):
        class Vazio:
            def names(self):
                return []
        with self.assertRaisesRegex(titulos.ErroCabecalho, "goldtrade"):
            titulos.aplicar(Vazio(), {"personalizacoes": {"janelas": []}})


if __name__ == "__main__":
    unittest.main()
